"""Build T-021 architecture-aware datasets in one clean pass per repository.

Preserves ALL previous artifacts untouched (`szz_commits*.parquet`,
`prioritization_candidates*.parquet`). Clones each upstream repo bare into `%TEMP%`
one at a time and deletes read-only Git packfiles immediately in `finally:`.

Outputs (under `%LOCALAPPDATA%/codeguard-ai/data/defects4j/traces/`):
1. `prioritization_candidates_v3.parquet` — pre-fix (`bug_sha`) receiver-resolved
   architecture impact layers (`syntax_direct` vs `inferred_heuristic`, hops 0..4,
   separate `< buggy_ts` historical `co_change`, affected prod classes per test,
   and `static_relevance_v21`) for `EXP-P-003`.
2. `szz_v2_arch_features.parquet` — strictly pre-commit (`commit.parents[0]`)
   architecture metrics (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`,
   `call_cohesion_proxy`, complexity, methods count, test-link gaps) aligned to
   `szz_commits_v2.parquet` for `EXP-R-003`.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

from git import Repo
import networkx as nx
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from architecture_intelligence import (  # noqa: E402
    analyze_change_impact,
    build_architecture_graph,
    compute_component_metrics,
)
from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.defects4j.szz_and_analyzer import _map_patch_to_pre_fix_methods  # noqa: E402
from repository_analyzer.ast_parser import parse_java_source  # noqa: E402
from repository_analyzer.git_diff import parse_unified_diff  # noqa: E402
from repository_analyzer.models import JavaFileInfo  # noqa: E402
from repository_analyzer.test_mapper import discover_tests, map_tests_to_change  # noqa: E402

PROJECT_REPO_URLS: dict[str, str] = {
    "Csv": "https://github.com/apache/commons-csv.git",
    "Codec": "https://github.com/apache/commons-codec.git",
    "Time": "https://github.com/JodaOrg/joda-time.git",
    "Cli": "https://github.com/apache/commons-cli.git",
    "Lang": "https://github.com/apache/commons-lang.git",
}

ARCH_FEATURE_COLUMNS: tuple[str, ...] = (
    "arch_max_ca",
    "arch_sum_ca",
    "arch_max_ce",
    "arch_mean_ce",
    "arch_max_instability",
    "arch_mean_instability",
    "arch_max_pagerank",
    "arch_max_betweenness",
    "arch_max_complexity",
    "arch_mean_complexity",
    "arch_min_call_cohesion",
    "arch_max_methods_count",
    "arch_frac_no_direct_test_link",
    "arch_matched_prod_classes",
)


def _force_remove_tree(path: Path) -> None:
    """Remove directory tree including read-only Git packfiles on Windows."""
    if not path.exists():
        return

    def _on_error(func, fpath, _exc_info) -> None:
        try:
            os.chmod(fpath, stat.S_IWRITE)
            func(fpath)
        except OSError:
            pass

    shutil.rmtree(path, onerror=_on_error)


def _load_java_files_from_tree(
    commit_tree,
    blob_cache: dict[str, JavaFileInfo],
) -> tuple[dict[str, JavaFileInfo], str]:
    """Parse `.java` blobs from a Git tree with content-addressed caching."""
    head_map: dict[str, JavaFileInfo] = {}
    sig_parts: list[str] = []
    for blob in commit_tree.traverse():
        if blob.type == "blob" and blob.path.endswith(".java"):
            norm_path = blob.path.replace("\\", "/")
            cache_key = f"{blob.hexsha}:{norm_path}"
            if cache_key not in blob_cache:
                blob_cache[cache_key] = parse_java_source(
                    blob.data_stream.read(), file_path=norm_path
                )
            head_map[norm_path] = blob_cache[cache_key]
            sig_parts.append(cache_key)
    return head_map, "|".join(sorted(sig_parts))


def _is_test_java_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return norm.endswith(".java") and (
        "/src/test/" in f"/{norm}"
        or norm.endswith(("Test.java", "Tests.java", "TestCase.java", "IT.java"))
    )


def _preload_repo_commit_files(tmp_bare: Path) -> list[tuple[int, tuple[str, ...]]]:
    """Read `(committed_ts, java_files)` newest-first in one fast `git log` call."""
    proc = subprocess.run(
        [
            "git",
            "--git-dir",
            str(tmp_bare),
            "log",
            "--name-only",
            "--pretty=format:__CG_COMMIT__%ct",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        check=True,
    )
    entries: list[tuple[int, tuple[str, ...]]] = []
    cur_ts: int | None = None
    cur_files: list[str] = []
    for raw in proc.stdout.splitlines():
        if raw.startswith("__CG_COMMIT__"):
            if cur_ts is not None:
                entries.append((cur_ts, tuple(cur_files)))
            cur_ts = int(raw[len("__CG_COMMIT__") :].strip())
            cur_files = []
        else:
            fp = raw.strip().replace("\\", "/")
            if fp.endswith(".java"):
                cur_files.append(fp)
    if cur_ts is not None:
        entries.append((cur_ts, tuple(cur_files)))
    entries.sort(key=lambda item: item[0], reverse=True)
    return entries


def _inject_past_co_change_graph(
    commit_files_log: list[tuple[int, tuple[str, ...]]],
    file_to_classes: dict[str, tuple[str, ...]],
    cutoff_ts: int,
    max_history_commits: int = 500,
    max_files_per_commit: int = 20,
    min_co_change_count: int = 2,
) -> nx.Graph:
    """Build separate undirected `co_change_graph` strictly from commits `< cutoff_ts`."""
    class_support: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    used = 0
    for ts_val, java_files in commit_files_log:
        if ts_val >= cutoff_ts:
            continue
        if used >= max_history_commits:
            break
        used += 1
        if len(java_files) > max_files_per_commit:
            continue
        touched_classes: set[str] = set()
        for fp in java_files:
            touched_classes.update(file_to_classes.get(fp, ()))
        if len(touched_classes) < 2:
            continue
        for cls_name in touched_classes:
            class_support[cls_name] += 1
        for a, b in combinations(sorted(touched_classes), 2):
            pair_counts[(a, b)] += 1

    co_graph = nx.Graph()
    for (a, b), count in sorted(pair_counts.items()):
        if count < min_co_change_count:
            continue
        sup_a = class_support[a]
        sup_b = class_support[b]
        denom = sup_a + sup_b - count
        co_graph.add_edge(
            a,
            b,
            co_change_count=int(count),
            jaccard=round(count / denom, 4) if denom > 0 else 0.0,
            provenance="historical_cochange",
        )
    return co_graph


def _build_candidates_v3_for_bug(
    repo: Repo,
    commit_files_log: list[tuple[int, tuple[str, ...]]],
    bug_row: dict[str, object],
    blob_cache: dict[str, JavaFileInfo],
) -> list[dict[str, object]]:
    """Extract strictly pre-fix (`bug_sha`) impact-layered candidate rows for one bug."""
    bug_sha = str(bug_row["revision_buggy"])
    patch_txt = str(bug_row.get("minimized_patch") or bug_row.get("fix_commit_diff") or "")
    changed_files = parse_unified_diff(patch_txt)

    commit_obj = repo.commit(bug_sha)
    buggy_ts = int(commit_obj.committed_date)
    head_map, _ = _load_java_files_from_tree(commit_obj.tree, blob_cache)
    parsed_files = [head_map[k] for k in sorted(head_map)]

    # Build layered ArchitectureGraph strictly from `bug_sha` + fast preloaded `< buggy_ts` co-change
    base_arch = build_architecture_graph(
        parsed_files,
        repo_path=None,
        cutoff_ts=buggy_ts,
        include_wildcard_imports=False,
    )
    co_graph = _inject_past_co_change_graph(
        commit_files_log,
        base_arch.file_to_classes,
        cutoff_ts=buggy_ts,
        max_history_commits=500,
        max_files_per_commit=20,
        min_co_change_count=2,
    )
    from dataclasses import replace
    arch = replace(base_arch, co_change_graph=co_graph)

    changed_methods = _map_patch_to_pre_fix_methods(changed_files, head_map)
    # Match changed class names from patch metadata + pre-fix AST methods
    changed_class_names: set[str] = {cm.qualified_name.rsplit(".", 1)[0] for cm in changed_methods}
    for cf in changed_files:
        if cf.is_java:
            f_info = head_map.get(cf.old_path or cf.path) or head_map.get(cf.path)
            if f_info is not None:
                for cls in f_info.classes:
                    if not cls.is_test_class:
                        changed_class_names.add(cls.qualified_name)

    meta_modified_classes = {
        c.strip() for c in str(bug_row.get("classes_modified") or "").split(";") if c.strip()
    }
    if not changed_class_names:
        changed_class_names.update(meta_modified_classes)

    changed_method_keys = {cm.signature_key for cm in changed_methods}

    # Impact reports: syntax_direct-only vs syntax_direct+inferred up to max_hops=4
    impact_all = analyze_change_impact(
        arch,
        changed_classes=changed_class_names,
        changed_methods=changed_method_keys,
        max_hops=4,
        include_inferred=True,
        include_wildcard=False,
        include_co_change=True,
    )
    impact_syntax = analyze_change_impact(
        arch,
        changed_classes=changed_class_names,
        changed_methods=changed_method_keys,
        max_hops=4,
        include_inferred=False,
        include_wildcard=False,
        include_co_change=False,
    )

    co_change_by_cls: dict[str, tuple[int, float]] = {
        c.qualified_name: (c.co_change_count, c.jaccard)
        for c in impact_all.co_change_candidates
    }

    # Target affected production classes for Stage-2 diversity & affected-component coverage
    impacted_prod_set = {
        qname
        for qname, node in impact_all.impacted_nodes.items()
        if not node.is_test_class and node.distance <= 1
    }
    if not impacted_prod_set:
        impacted_prod_set = set(changed_class_names)

    # Also compute v2.1 baseline static scores (using receiver-resolved class_graph!)
    discovered = discover_tests(parsed_files)
    method_scores = map_tests_to_change(
        tests=discovered,
        changed_files=changed_files,
        changed_methods=changed_methods,
        dependency_graph=arch.class_graph,
    )
    score_by_class: dict[str, dict[str, object]] = {}
    for ms in method_scores:
        cls_qname = ms.test_name.rsplit(".", 1)[0]
        prev = score_by_class.get(cls_qname)
        if prev is None or ms.static_score > float(prev["static_score"]):
            score_by_class[cls_qname] = {
                "static_score": float(ms.static_score),
                "matched_methods_count": len(ms.matched_changed_methods),
                "matched_classes": set(ms.matched_changed_classes),
            }

    # Direct changed-method hit via overload-safe `method_call_graph`
    impacted_method_test_classes: set[str] = set()
    direct_method_syntax_classes: set[str] = set()
    for mkey in impact_all.impacted_method_keys:
        mdata = arch.method_call_graph.nodes.get(mkey, {})
        if mdata.get("is_test"):
            impacted_method_test_classes.add(str(mdata.get("class_qname", "")))
    for mkey in impact_syntax.impacted_method_keys:
        mdata = arch.method_call_graph.nodes.get(mkey, {})
        if mdata.get("is_test"):
            direct_method_syntax_classes.add(str(mdata.get("class_qname", "")))

    timings: dict[str, float] = json.loads(str(bug_row.get("class_timings_json") or "{}"))
    relevant_set = {
        c.strip() for c in str(bug_row.get("relevant_test_classes") or "").split(";") if c.strip()
    }
    trigger_methods = [
        t.strip() for t in str(bug_row.get("trigger_tests") or "").split(";") if t.strip()
    ]
    trigger_classes = {t.split("::", 1)[0] for t in trigger_methods}
    pre_existing_trig_classes = {
        c.strip()
        for c in str(bug_row.get("pre_existing_trigger_classes") or "").split(";")
        if c.strip()
    }
    all_candidate_classes = sorted(set(timings.keys()) | trigger_classes)

    rows: list[dict[str, object]] = []
    for test_cls in all_candidate_classes:
        dur = float(timings.get(test_cls, 0.01))
        ast_info = score_by_class.get(test_cls)
        static_rel_v21 = float(ast_info["static_score"]) if ast_info is not None else 0.0
        matched_m_cnt = int(ast_info["matched_methods_count"]) if ast_info is not None else 0

        # Mirror fallback matching package + Test/Tests suffix
        is_mirror = False
        for mod_c in changed_class_names | meta_modified_classes:
            mod_simple = mod_c.rsplit(".", 1)[-1]
            mod_pkg = mod_c.rsplit(".", 1)[0] if "." in mod_c else ""
            cls_simple = test_cls.rsplit(".", 1)[-1]
            cls_pkg = test_cls.rsplit(".", 1)[0] if "." in test_cls else ""
            if cls_pkg == mod_pkg and cls_simple in {f"{mod_simple}Test", f"{mod_simple}Tests", f"{mod_simple}IT"}:
                is_mirror = True
                if ast_info is None:
                    static_rel_v21 = max(static_rel_v21, 0.65)
                break

        in_all = impact_all.impacted_nodes.get(test_cls)
        in_syn = impact_syntax.impacted_nodes.get(test_cls)
        dist_all = in_all.distance if in_all is not None else -1
        dist_syntax = in_syn.distance if in_syn is not None else -1
        weak_prov = in_all.weakest_provenance if in_all is not None else "none"

        # Determine production components covered directly by this test (for diversity & coverage!)
        covered_prod: set[str] = set()
        if test_cls in arch.class_graph:
            for succ in arch.class_graph.successors(test_cls):
                if succ in impacted_prod_set:
                    covered_prod.add(succ)
        if ast_info is not None:
            covered_prod.update(ast_info["matched_classes"] & impacted_prod_set)  # type: ignore[operator]
        if is_mirror:
            for mod_c in changed_class_names:
                if mod_c in impacted_prod_set and mod_c.rsplit(".", 1)[-1] + "Test" in test_cls:
                    covered_prod.add(mod_c)

        # Also check if this test co-changed directly with any changed class (kept strictly separate!)
        co_cnt, co_jac = co_change_by_cls.get(test_cls, (0, 0.0))

        # Check whether any direct successor prod class co-changed with changed class?
        # Keep co-change strictly as test-to-changed-class historical coupling here.
        direct_call_hit = test_cls in impacted_method_test_classes
        direct_call_syntax_hit = test_cls in direct_method_syntax_classes

        rows.append(
            {
                "project": str(bug_row["project"]),
                "bug_id": int(bug_row["bug_id"]),
                "buggy_ts": buggy_ts,
                "test_class": test_cls,
                "duration_seconds": max(dur, 1e-3),
                "static_relevance_v21": static_rel_v21,
                "matched_methods_count": matched_m_cnt,
                "dist_all": int(dist_all),
                "dist_syntax_only": int(dist_syntax),
                "weakest_provenance": weak_prov,
                "direct_method_call_hit": int(direct_call_hit),
                "direct_method_syntax_hit": int(direct_call_syntax_hit),
                "is_mirror_test": int(is_mirror),
                "co_change_count": int(co_cnt),
                "co_change_jaccard": float(co_jac),
                "is_d4j_relevant": int(test_cls in relevant_set),
                "is_trigger_class": int(test_cls in trigger_classes),
                "is_pre_existing_trigger": int(test_cls in pre_existing_trig_classes),
                "num_changed_methods": len(changed_methods),
                "num_changed_classes": len(meta_modified_classes or changed_class_names),
                "impacted_prod_total": len(impacted_prod_set),
                "covered_impacted_prod_json": json.dumps(sorted(covered_prod)),
                "impacted_prod_universe_json": json.dumps(sorted(impacted_prod_set)),
            }
        )
    return rows


def _extract_precommit_arch_features(
    repo: Repo,
    szz_proj_df: pd.DataFrame,
    blob_cache: dict[str, JavaFileInfo],
    metrics_cache: dict[str, tuple[dict[str, object], dict[str, tuple[str, ...]]]],
) -> list[dict[str, object]]:
    """Compute strictly pre-commit (`commit.parents[0]`) architecture features per SZZ commit."""
    out_rows: list[dict[str, object]] = []
    # Sort chronologically so cache hits maximize between adjacent commits
    ordered_df = szz_proj_df.sort_values(["committed_ts", "sha"], kind="mergesort")

    for _, row in ordered_df.iterrows():
        sha = str(row["sha"])
        project = str(row["project"])
        base_nan = {col: float("nan") for col in ARCH_FEATURE_COLUMNS}
        base_nan["arch_matched_prod_classes"] = 0.0

        try:
            commit_obj = repo.commit(sha)
        except Exception:
            out_rows.append({"project": project, "sha": sha, "parent_sha": "", "parent_ts_le_commit": 1, **base_nan})
            continue

        if not commit_obj.parents:
            out_rows.append({"project": project, "sha": sha, "parent_sha": "", "parent_ts_le_commit": 1, **base_nan})
            continue

        parent = commit_obj.parents[0]
        parent_ts_ok = int(int(parent.committed_date) <= int(commit_obj.committed_date))

        touched_files = [
            str(fp).replace("\\", "/")
            for fp in json.loads(str(row["touched_files_json"] or "[]"))
        ]
        touched_prod_java = [fp for fp in touched_files if fp.endswith(".java") and not _is_test_java_path(fp)]
        if not touched_prod_java:
            out_rows.append(
                {
                    "project": project,
                    "sha": sha,
                    "parent_sha": parent.hexsha,
                    "parent_ts_le_commit": parent_ts_ok,
                    **base_nan,
                }
            )
            continue

        head_map, tree_sig = _load_java_files_from_tree(parent.tree, blob_cache)
        # Only build graph if at least one touched prod file existed strictly pre-commit
        existing_touched = [fp for fp in touched_prod_java if fp in head_map]
        if not existing_touched:
            out_rows.append(
                {
                    "project": project,
                    "sha": sha,
                    "parent_sha": parent.hexsha,
                    "parent_ts_le_commit": parent_ts_ok,
                    **base_nan,
                }
            )
            continue

        if tree_sig not in metrics_cache:
            parsed_files = [head_map[k] for k in sorted(head_map)]
            arch = build_architecture_graph(
                parsed_files,
                repo_path=None,  # co-change omitted here; repo commit history already in F1/F2
                include_wildcard_imports=False,
            )
            comp_metrics = compute_component_metrics(
                arch,
                include_inferred_edges=True,
                max_betweenness_nodes=800,
            )
            metrics_cache[tree_sig] = (comp_metrics, arch.file_to_classes)

        comp_metrics, file_to_classes = metrics_cache[tree_sig]
        matched_ms = []
        seen_cls: set[str] = set()
        for fp in existing_touched:
            for cls_q in file_to_classes.get(fp, ()):
                if cls_q in seen_cls:
                    continue
                m = comp_metrics.get(cls_q)
                if m is not None and not m.is_test_class:
                    seen_cls.add(cls_q)
                    matched_ms.append(m)

        if not matched_ms:
            out_rows.append(
                {
                    "project": project,
                    "sha": sha,
                    "parent_sha": parent.hexsha,
                    "parent_ts_le_commit": parent_ts_ok,
                    **base_nan,
                }
            )
            continue

        cas = [m.afferent_coupling for m in matched_ms]
        ces = [m.efferent_coupling for m in matched_ms]
        instabs = [m.instability for m in matched_ms if m.instability is not None]
        prs = [m.pagerank for m in matched_ms]
        bws = [m.betweenness_centrality for m in matched_ms if m.betweenness_centrality is not None]
        max_ccs = [m.max_complexity for m in matched_ms]
        mean_ccs = [m.mean_complexity for m in matched_ms]
        cohs = [m.call_cohesion_proxy for m in matched_ms if m.call_cohesion_proxy is not None]
        mcnts = [m.methods_count for m in matched_ms]
        no_test_frac = sum(1 for m in matched_ms if not m.has_direct_test_link) / len(matched_ms)

        out_rows.append(
            {
                "project": project,
                "sha": sha,
                "parent_sha": parent.hexsha,
                "parent_ts_le_commit": parent_ts_ok,
                "arch_max_ca": float(max(cas)),
                "arch_sum_ca": float(sum(cas)),
                "arch_max_ce": float(max(ces)),
                "arch_mean_ce": float(np.mean(ces)),
                "arch_max_instability": float(max(instabs)) if instabs else float("nan"),
                "arch_mean_instability": float(np.mean(instabs)) if instabs else float("nan"),
                "arch_max_pagerank": float(max(prs)),
                "arch_max_betweenness": float(max(bws)) if bws else float("nan"),
                "arch_max_complexity": float(max(max_ccs)),
                "arch_mean_complexity": float(np.mean(mean_ccs)),
                "arch_min_call_cohesion": float(min(cohs)) if cohs else float("nan"),
                "arch_max_methods_count": float(max(mcnts)),
                "arch_frac_no_direct_test_link": float(no_test_frac),
                "arch_matched_prod_classes": float(len(matched_ms)),
            }
        )
    return out_rows


def main() -> None:
    d4j_dir = resolve_defects4j_dir()
    trace_dir = d4j_dir / "traces"
    szz_v2 = pd.read_parquet(trace_dir / "szz_commits_v2.parquet")

    cand_rows: list[dict[str, object]] = []
    arch_rows: list[dict[str, object]] = []

    for pid, repo_url in PROJECT_REPO_URLS.items():
        bt_path = trace_dir / f"{pid}_bug_traces.parquet"
        if not bt_path.exists():
            print(f"[{pid}] Missing {bt_path}, skipping.", flush=True)
            continue

        bt_df = pd.read_parquet(bt_path)
        szz_proj_df = szz_v2[szz_v2["project"] == pid].copy()
        tmp_bare = Path(tempfile.gettempdir()) / f"cg_bare_t021_{pid}"
        _force_remove_tree(tmp_bare)

        print(f"[{pid}] Cloning bare repo ...", flush=True)
        subprocess.run(
            ["git", "clone", "--bare", repo_url, str(tmp_bare)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            repo = Repo(tmp_bare)
            blob_cache: dict[str, JavaFileInfo] = {}
            metrics_cache: dict[str, tuple[dict[str, object], dict[str, tuple[str, ...]]]] = {}
            commit_files_log = _preload_repo_commit_files(tmp_bare)
            print(f"[{pid}] Preloaded {len(commit_files_log)} commits for `< buggy_ts` co-change", flush=True)

            p_cand_cnt = 0
            for _, row in bt_df.iterrows():
                try:
                    cands = _build_candidates_v3_for_bug(repo, commit_files_log, row.to_dict(), blob_cache)
                    cand_rows.extend(cands)
                    p_cand_cnt += len(cands)
                except Exception as exc:
                    print(f"  [{pid} bug {row['bug_id']}] cand warn: {exc}", flush=True)
            print(f"[{pid}] Candidates v3: {p_cand_cnt} rows across {len(bt_df)} bugs", flush=True)

            p_arch = _extract_precommit_arch_features(repo, szz_proj_df, blob_cache, metrics_cache)
            arch_rows.extend(p_arch)
            matched_cnt = sum(1 for r in p_arch if r["arch_matched_prod_classes"] > 0)
            print(
                f"[{pid}] Arch features: {len(p_arch)} commits ({matched_cnt} matched pre-commit prod classes, "
                f"{len(metrics_cache)} unique parent Java trees)",
                flush=True,
            )
        finally:
            _force_remove_tree(tmp_bare)

    cand_df = pd.DataFrame(cand_rows)
    cand_out = trace_dir / "prioritization_candidates_v3.parquet"
    cand_df.to_parquet(cand_out, index=False)

    arch_df = pd.DataFrame(arch_rows)
    arch_out = trace_dir / "szz_v2_arch_features.parquet"
    arch_df.to_parquet(arch_out, index=False)

    pre = cand_df[cand_df["is_pre_existing_trigger"] == 1]
    non = cand_df[cand_df["is_pre_existing_trigger"] == 0]
    print(f"\nSaved {len(cand_df)} v3 candidate pairs -> {cand_out}")
    print(
        f"  pre-existing triggers: n={len(pre)}, "
        f"syntax_h2={float(((pre['dist_syntax_only']>=0)&(pre['dist_syntax_only']<=2)).mean()):.1%}, "
        f"all_h2={float(((pre['dist_all']>=0)&(pre['dist_all']<=2)).mean()):.1%}, "
        f"co_change={float((pre['co_change_count']>0).mean()):.1%}"
    )
    print(
        f"  non-triggers: n={len(non)}, "
        f"syntax_h2={float(((non['dist_syntax_only']>=0)&(non['dist_syntax_only']<=2)).mean()):.1%}, "
        f"all_h2={float(((non['dist_all']>=0)&(non['dist_all']<=2)).mean()):.1%}, "
        f"co_change={float((non['co_change_count']>0).mean()):.1%}"
    )
    print(f"Saved {len(arch_df)} pre-commit arch rows -> {arch_out}")
    print(
        f"  matched prod classes > 0: {int((arch_df['arch_matched_prod_classes']>0).sum())}/{len(arch_df)}, "
        f"parent_ts_le_commit: {int(arch_df['parent_ts_le_commit'].sum())}/{len(arch_df)}"
    )


if __name__ == "__main__":
    main()
