"""Precise patch-line SZZ blame tracing and repository-analyzer candidate extraction."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
import re
import subprocess

from git import Repo

from repository_analyzer.ast_parser import parse_java_source
from repository_analyzer.dependency_graph import build_dependency_graph
from repository_analyzer.git_diff import parse_unified_diff
from repository_analyzer.models import ChangedFile, ChangedMethodRecord, JavaFileInfo
from repository_analyzer.test_mapper import discover_tests, map_tests_to_change

logger = logging.getLogger(__name__)

_HUNK_HDR_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_DIFF_HDR_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_PORCELAIN_SHA_RE = re.compile(r"^([0-9a-f]{40})\s+\d+\s+\d+")
_TRIVIAL_PUNCT_RE = re.compile(r"^[{}\[\]();,\s]+$")


def is_meaningful_code_line(line: str) -> bool:
    """Return False for blank, comment, Javadoc, import/package, or brace-only lines."""
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith(("//", "/*", "*", "*/", "package ", "import ")):
        return False
    if _TRIVIAL_PUNCT_RE.match(stripped):
        return False
    return True


def _is_test_java_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return norm.endswith(".java") and (
        "/src/test/" in f"/{norm}"
        or norm.endswith(("Test.java", "Tests.java", "TestCase.java", "IT.java"))
    )


def parse_numstat_output(numstat_text: str) -> dict[str, object]:
    """Parse untruncated `git diff --numstat` output into exact commit diffusion features."""
    lines_added = 0
    lines_deleted = 0
    num_java = 0
    num_prod_java = 0
    num_test_java = 0
    num_files = 0
    per_file_churn: list[int] = []
    touched_files: list[str] = []

    for raw in (numstat_text or "").splitlines():
        parts = raw.split("\t", 2)
        if len(parts) != 3:
            continue
        add_s, del_s, fpath = parts
        norm_path = fpath.strip().replace("\\", "/")
        num_files += 1
        touched_files.append(norm_path)
        if norm_path.endswith(".java"):
            num_java += 1
            if _is_test_java_path(norm_path):
                num_test_java += 1
            else:
                num_prod_java += 1
        if add_s == "-" or del_s == "-":
            # Binary file entry
            continue
        adds = int(add_s)
        dels = int(del_s)
        lines_added += adds
        lines_deleted += dels
        churn = adds + dels
        if churn > 0:
            per_file_churn.append(churn)

    total_churn = lines_added + lines_deleted
    max_file_churn = max(per_file_churn) if per_file_churn else 0
    entropy = 0.0
    if total_churn > 0 and len(per_file_churn) > 1:
        for fc in per_file_churn:
            p = fc / total_churn
            if p > 0.0:
                entropy -= p * math.log2(p)

    return {
        "lines_added": float(lines_added),
        "lines_deleted": float(lines_deleted),
        "total_churn": float(total_churn),
        "num_files_changed": float(num_files),
        "num_java_files_changed": float(num_java),
        "num_prod_java_files_changed": float(num_prod_java),
        "num_test_files_changed": float(num_test_java),
        "max_file_churn": float(max_file_churn),
        "change_entropy": float(entropy),
        "add_delete_ratio": float(lines_added / max(lines_deleted, 1)),
        "touched_files": tuple(touched_files),
    }


def extract_blame_target_lines(
    patch_text: str,
    filter_non_code: bool = True,
    include_pure_insertions: bool = False,
) -> dict[str, list[tuple[int, int]]]:
    """Extract pre-fix line spans to blame (excluding untouched -U3 context lines).

    Args:
        patch_text: Unified diff text for a bug-fixing commit.
        filter_non_code: When True (v2 default), skips blank, comment, Javadoc, import/package,
            and brace-only deleted lines to reduce formatting/documentation blame noise.
        include_pure_insertions: When False (v2 default), skips pure-insertion anchor lines
            (`+` without `-`) because the neighboring pre-fix line is frequently unrelated.
    """
    targets: dict[str, list[tuple[int, int]]] = {}
    lines = (patch_text or "").splitlines()
    idx = 0
    n = len(lines)
    current_file: str | None = None

    while idx < n:
        line = lines[idx]
        m = _DIFF_HDR_RE.match(line)
        if m:
            current_file = m.group(1).strip().replace("\\", "/")
            idx += 1
            continue
        if current_file and line.startswith("--- a/"):
            current_file = line[len("--- a/") :].strip().replace("\\", "/")
            idx += 1
            continue

        hm = _HUNK_HDR_RE.match(line)
        if hm and current_file:
            old_line = int(hm.group(1))
            idx += 1
            deleted_nums: list[int] = []
            anchor_nums: list[int] = []
            saw_plus_without_minus = False

            while idx < n and not lines[idx].startswith(("diff --git ", "@@ ")):
                hline = lines[idx]
                if hline.startswith("-") and not hline.startswith("--- "):
                    body = hline[1:]
                    if not filter_non_code or is_meaningful_code_line(body):
                        deleted_nums.append(old_line)
                    old_line += 1
                    saw_plus_without_minus = False
                elif hline.startswith("+") and not hline.startswith("+++ "):
                    if include_pure_insertions and not deleted_nums and not saw_plus_without_minus:
                        anchor_nums.append(max(1, old_line))
                        saw_plus_without_minus = True
                elif not hline.startswith("\\"):
                    old_line += 1
                idx += 1

            chosen = deleted_nums if deleted_nums else (anchor_nums if include_pure_insertions else [])
            if chosen:
                chosen_sorted = sorted(set(chosen))
                spans = targets.setdefault(current_file, [])
                start = prev = chosen_sorted[0]
                for val in chosen_sorted[1:]:
                    if val == prev + 1:
                        prev = val
                    else:
                        spans.append((start, prev))
                        start = prev = val
                spans.append((start, prev))
            continue
        idx += 1

    return targets


def trace_szz_inducing_commits(
    git_dir: str | Path,
    bug_sha: str,
    fix_sha: str,
    patch_text: str,
    ignore_ws_and_moves: bool = True,
    filter_non_code: bool = True,
    include_pure_insertions: bool = False,
    fixed_ts: int | None = None,
) -> set[str]:
    """Run `git blame --porcelain` on modified/deleted pre-fix lines at `bug_sha`."""
    targets = extract_blame_target_lines(
        patch_text,
        filter_non_code=filter_non_code,
        include_pure_insertions=include_pure_insertions,
    )
    inducing: set[str] = set()
    blame_flags = ["--porcelain"]
    if ignore_ws_and_moves:
        blame_flags.extend(["-w", "-M", "-C"])

    for fpath, spans in targets.items():
        for start, end in spans:
            proc = subprocess.run(
                [
                    "git",
                    "--git-dir",
                    str(git_dir),
                    "blame",
                    *blame_flags,
                    f"-L{start},{end}",
                    bug_sha,
                    "--",
                    fpath,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                errors="replace",
            )
            if proc.returncode != 0:
                continue
            cur_sha: str | None = None
            cur_time: int | None = None
            commit_times: dict[str, int] = {}
            for out_line in proc.stdout.splitlines():
                m = _PORCELAIN_SHA_RE.match(out_line)
                if m:
                    cur_sha = m.group(1)
                    cur_time = commit_times.get(cur_sha)
                    if cur_sha != fix_sha and cur_sha != "0" * 40:
                        if fixed_ts is None or cur_time is None or cur_time < fixed_ts:
                            inducing.add(cur_sha)
                elif cur_sha and out_line.startswith("committer-time "):
                    ts_val = int(out_line.split(" ", 1)[1].strip())
                    commit_times[cur_sha] = ts_val
                    if fixed_ts is not None and ts_val >= fixed_ts and cur_sha in inducing:
                        inducing.discard(cur_sha)
    return inducing


def _map_patch_to_pre_fix_methods(
    changed_files: list[ChangedFile],
    pre_fix_map: dict[str, JavaFileInfo],
) -> list[ChangedMethodRecord]:
    """Map patch hunks using pre-fix (`old_line_range`) coordinates against `bug_sha` AST."""
    records: list[ChangedMethodRecord] = []
    seen: set[str] = set()
    for cf in changed_files:
        if not cf.is_java:
            continue
        f_info = pre_fix_map.get(cf.old_path or cf.path) or pre_fix_map.get(cf.path)
        if f_info is None:
            continue
        for cls in f_info.classes:
            for method in cls.methods:
                for hunk in cf.hunks:
                    old_r = hunk.old_line_range
                    overlaps = (
                        old_r is not None
                        and old_r[0] <= method.end_line
                        and method.start_line <= old_r[1]
                    ) or (
                        old_r is None and method.start_line <= hunk.old_start <= method.end_line
                    )
                    if overlaps and method.qualified_name not in seen:
                        seen.add(method.qualified_name)
                        records.append(
                            ChangedMethodRecord(
                                file_path=f_info.file_path,
                                qualified_name=method.qualified_name,
                                class_name=cls.name,
                                method_name=method.name,
                                change_reason="modified",
                                overlapping_added_lines=len(hunk.added_lines),
                                overlapping_deleted_lines=len(hunk.deleted_lines),
                                cyclomatic_complexity=method.cyclomatic_complexity,
                            )
                        )
                        break
    return records


def build_test_class_candidates_for_bug(
    repo: Repo,
    bug_row: dict[str, object],
    blob_cache: dict[str, JavaFileInfo],
    risk_score: float = 0.5,
) -> list[dict[str, object]]:
    """Run repository_analyzer on a historical Defects4J `bug_sha` to score test classes.

    All source ASTs and dependency edges are extracted strictly from `bug_sha` (pre-fix),
    never from `fix_sha` source files, and pre-existing vs. patch-added trigger flags are tracked.
    """
    bug_sha = str(bug_row["revision_buggy"])
    patch_txt = str(bug_row.get("minimized_patch") or bug_row.get("fix_commit_diff") or "")
    changed_files = parse_unified_diff(patch_txt)

    commit_obj = repo.commit(bug_sha)
    head_map: dict[str, JavaFileInfo] = {}
    for blob in commit_obj.tree.traverse():
        if blob.type == "blob" and blob.path.endswith(".java"):
            norm_path = blob.path.replace("\\", "/")
            cache_key = f"{blob.hexsha}:{norm_path}"
            if cache_key not in blob_cache:
                raw = blob.data_stream.read()
                blob_cache[cache_key] = parse_java_source(raw, file_path=norm_path)
            head_map[norm_path] = blob_cache[cache_key]

    parsed_files = [head_map[k] for k in sorted(head_map)]
    changed_methods = _map_patch_to_pre_fix_methods(changed_files, head_map)
    dep_graph = build_dependency_graph(parsed_files)
    discovered = discover_tests(parsed_files)

    # Aggregate class-level D4J metadata & Ant JUnit durations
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

    # Score discovered test methods, then aggregate to test-class level matching JUnit class timings
    method_scores = map_tests_to_change(
        tests=discovered,
        changed_files=changed_files,
        changed_methods=changed_methods,
        dependency_graph=dep_graph,
    )
    score_by_class: dict[str, dict[str, object]] = {}
    for ms in method_scores:
        # Derive qualified class from test_name `pkg.Class.method`
        cls_qname = ms.test_name.rsplit(".", 1)[0]
        prev = score_by_class.get(cls_qname)
        if prev is None or ms.static_score > float(prev["static_score"]):
            score_by_class[cls_qname] = {
                "static_score": float(ms.static_score),
                "graph_distance": ms.graph_distance,
                "matched_methods_count": len(ms.matched_changed_methods),
            }

    # Ensure every timed test class in the suite is represented as a candidate
    all_candidate_classes = sorted(set(timings.keys()) | trigger_classes)
    # Fallback name-mirror match for any timed class whose test methods weren't discovered
    modified_cls_names = {
        c.strip() for c in str(bug_row.get("classes_modified") or "").split(";") if c.strip()
    }

    rows: list[dict[str, object]] = []
    for test_cls in all_candidate_classes:
        dur = float(timings.get(test_cls, 0.01))
        ast_info = score_by_class.get(test_cls)
        if ast_info is not None:
            static_rel = float(ast_info["static_score"])
            graph_dist = ast_info["graph_distance"]
        else:
            # Package + Test suffix fallback if class was in timings but parsed differently
            static_rel = 0.0
            graph_dist = None
            for mod_c in modified_cls_names:
                mod_simple = mod_c.rsplit(".", 1)[-1]
                mod_pkg = mod_c.rsplit(".", 1)[0] if "." in mod_c else ""
                cls_simple = test_cls.rsplit(".", 1)[-1]
                cls_pkg = test_cls.rsplit(".", 1)[0] if "." in test_cls else ""
                if cls_pkg == mod_pkg and cls_simple in {f"{mod_simple}Test", f"{mod_simple}Tests"}:
                    static_rel = 0.65
                    break

        rows.append(
            {
                "project": str(bug_row["project"]),
                "bug_id": int(bug_row["bug_id"]),
                "test_class": test_cls,
                "duration_seconds": max(dur, 1e-3),
                "static_relevance": static_rel,
                "graph_distance": -1 if graph_dist is None else int(graph_dist),
                "is_d4j_relevant": int(test_cls in relevant_set),
                "is_trigger_class": int(test_cls in trigger_classes),
                "is_pre_existing_trigger": int(test_cls in pre_existing_trig_classes),
                "change_risk_r": float(risk_score),
                "num_changed_methods": len(changed_methods),
            }
        )
    return rows
