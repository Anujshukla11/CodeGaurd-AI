"""Build leakage-safe SZZ v2 dataset and quantitatively audit v1 vs. v2 labels (`T-017`).

Preserves `szz_commits.parquet` (v1) completely untouched. Writes:
  - `%LOCALAPPDATA%/codeguard-ai/data/defects4j/traces/szz_commits_v2.parquet`
  - `experiments/results/szz_v1_vs_v2_audit.json`
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.defects4j.szz_and_analyzer import (  # noqa: E402
    parse_numstat_output,
    trace_szz_inducing_commits,
)

PROJECT_REPO_URLS: dict[str, str] = {
    "Csv": "https://github.com/apache/commons-csv.git",
    "Codec": "https://github.com/apache/commons-codec.git",
    "Time": "https://github.com/JodaOrg/joda-time.git",
    "Cli": "https://github.com/apache/commons-cli.git",
    "Lang": "https://github.com/apache/commons-lang.git",
}

EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
BULK_FILES_THRESHOLD = 20
BULK_CHURN_THRESHOLD = 1000


def _count_hunks_untruncated(git_dir: Path, sha: str, has_parent: bool) -> int:
    """Count unified diff hunk headers without truncating diff text."""
    base = f"{sha}~1" if has_parent else EMPTY_TREE_SHA
    proc = subprocess.run(
        ["git", "--git-dir", str(git_dir), "diff", "--unified=0", "--no-color", base, sha],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    if proc.returncode != 0:
        return 0
    return sum(1 for ln in proc.stdout.splitlines() if ln.startswith("@@ "))


def _get_commit_numstat(git_dir: Path, sha: str, has_parent: bool) -> dict[str, object]:
    """Fetch exact untruncated numstat metrics for commit `sha`."""
    base = f"{sha}~1" if has_parent else EMPTY_TREE_SHA
    proc = subprocess.run(
        ["git", "--git-dir", str(git_dir), "diff", "--numstat", "--no-renames", base, sha],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    if proc.returncode != 0:
        return parse_numstat_output("")
    return parse_numstat_output(proc.stdout)


def _has_parent(git_dir: Path, sha: str) -> bool:
    return (
        subprocess.run(
            ["git", "--git-dir", str(git_dir), "rev-parse", "--verify", f"{sha}~1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        == 0
    )


def _compute_full_repo_history_counts(
    git_dir: Path,
    target_shas: set[str],
) -> dict[str, dict[str, float]]:
    """Walk full repo history chronologically (`--name-only`) for unbiased past-only counts.

    Buffers updates per unique `committed_ts` so same-second commits never see each other.
    """
    proc = subprocess.run(
        [
            "git",
            "--git-dir",
            str(git_dir),
            "log",
            "--all",
            "--no-merges",
            "--reverse",
            "--format=__CG__%H|%ct|%ae",
            "--name-only",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
    )
    if proc.returncode != 0:
        return {}

    commits: list[tuple[str, int, str, list[str]]] = []
    cur_hdr: tuple[str, int, str] | None = None
    cur_files: list[str] = []
    for raw in proc.stdout.splitlines():
        if raw.startswith("__CG__"):
            if cur_hdr is not None:
                commits.append((cur_hdr[0], cur_hdr[1], cur_hdr[2], cur_files))
            parts = raw[len("__CG__") :].split("|", 2)
            if len(parts) == 3:
                cur_hdr = (parts[0], int(parts[1]), parts[2])
            else:
                cur_hdr = None
            cur_files = []
        elif cur_hdr is not None and raw.strip():
            cur_files.append(raw.strip().replace("\\", "/"))
    if cur_hdr is not None:
        commits.append((cur_hdr[0], cur_hdr[1], cur_hdr[2], cur_files))

    # Strict timestamp sort across full repo
    commits.sort(key=lambda item: (item[1], item[0]))

    file_counts: dict[str, int] = {}
    author_counts: dict[str, int] = {}
    out: dict[str, dict[str, float]] = {}

    idx = 0
    n = len(commits)
    while idx < n:
        ts_val = commits[idx][1]
        batch_end = idx
        while batch_end < n and commits[batch_end][1] == ts_val:
            batch_end += 1

        # Read counts BEFORE updating any commit sharing `ts_val`
        for sha, _, email, files in commits[idx:batch_end]:
            if sha in target_shas:
                if files:
                    fcs = [file_counts.get(fp, 0) for fp in files]
                    mx = float(max(fcs))
                    mn = float(sum(fcs) / len(fcs))
                else:
                    mx = mn = 0.0
                out[sha] = {
                    "repo_prior_max_file_commits": mx,
                    "repo_prior_mean_file_commits": mn,
                    "repo_prior_author_commits": float(author_counts.get(email, 0)),
                }

        # Apply updates strictly after `ts_val` batch
        for _, _, email, files in commits[idx:batch_end]:
            for fp in files:
                file_counts[fp] = file_counts.get(fp, 0) + 1
            if email:
                author_counts[email] = author_counts.get(email, 0) + 1
        idx = batch_end

    return out


def main() -> None:
    d4j_dir = resolve_defects4j_dir()
    trace_dir = d4j_dir / "traces"
    v1_df = pd.read_parquet(trace_dir / "szz_commits.parquet")
    v1_buggy_by_proj = {
        str(p): set(g.loc[g["is_buggy_commit"] == 1, "sha"].astype(str))
        for p, g in v1_df.groupby("project")
    }

    all_v2_rows: list[dict[str, object]] = []
    project_audits: dict[str, dict[str, object]] = {}
    dropped_examples: list[dict[str, object]] = []
    added_examples: list[dict[str, object]] = []
    kept_examples: list[dict[str, object]] = []

    for pid, repo_url in PROJECT_REPO_URLS.items():
        bt_path = trace_dir / f"{pid}_bug_traces.parquet"
        if not bt_path.exists():
            print(f"[{pid}] Missing {bt_path}, skipping.")
            continue

        bt_df = pd.read_parquet(bt_path)
        tmp_bare = Path(tempfile.gettempdir()) / f"cg_bare_v2_{pid}"
        if tmp_bare.exists():
            shutil.rmtree(tmp_bare, ignore_errors=True)

        print(f"[{pid}] Cloning bare repo from {repo_url} ...", flush=True)
        subprocess.run(
            ["git", "clone", "--bare", repo_url, str(tmp_bare)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        try:
            fix_shas = set(bt_df["revision_fixed"].astype(str))
            v1_live_shas: set[str] = set()
            v2_inducing_shas: set[str] = set()
            earliest_fixed_ts_map: dict[str, int] = {}
            bugs_by_sha_v2: dict[str, list[int]] = {}
            bugs_by_sha_v1: dict[str, list[int]] = {}
            n_bugs_with_zero_v2_targets = 0

            for _, row in bt_df.iterrows():
                bug_id = int(row["bug_id"])
                bug_sha = str(row["revision_buggy"])
                fix_sha = str(row["revision_fixed"])
                patch_txt = str(row["minimized_patch"] or row["fix_commit_diff"] or "")
                fixed_dt = pd.to_datetime(row["date_fixed"], format="mixed", utc=True)
                fixed_ts = int(fixed_dt.timestamp())

                s1 = trace_szz_inducing_commits(
                    tmp_bare,
                    bug_sha,
                    fix_sha,
                    patch_txt,
                    ignore_ws_and_moves=False,
                    filter_non_code=False,
                    include_pure_insertions=True,
                    fixed_ts=None,
                )
                s2 = trace_szz_inducing_commits(
                    tmp_bare,
                    bug_sha,
                    fix_sha,
                    patch_txt,
                    ignore_ws_and_moves=True,
                    filter_non_code=True,
                    include_pure_insertions=False,
                    fixed_ts=fixed_ts,
                )
                if not s2:
                    n_bugs_with_zero_v2_targets += 1

                for sha in s1:
                    v1_live_shas.add(sha)
                    bugs_by_sha_v1.setdefault(sha, []).append(bug_id)
                for sha in s2:
                    v2_inducing_shas.add(sha)
                    bugs_by_sha_v2.setdefault(sha, []).append(bug_id)
                    prev = earliest_fixed_ts_map.get(sha)
                    if prev is None or fixed_ts < prev:
                        earliest_fixed_ts_map[sha] = fixed_ts

            bug_dates = pd.to_datetime(bt_df["date_fixed"], format="mixed", utc=True)
            min_ts = int(bug_dates.min().timestamp()) - 365 * 86400
            max_ts = int(bug_dates.max().timestamp()) + 30 * 86400

            log_lines = subprocess.check_output(
                [
                    "git",
                    "--git-dir",
                    str(tmp_bare),
                    "log",
                    "--all",
                    "--no-merges",
                    f"--since=@{min_ts}",
                    f"--until=@{max_ts}",
                    "--format=%H|%ct|%ae|%s",
                ],
                text=True,
                errors="replace",
            ).splitlines()

            window_shas: set[str] = set()
            clean_pool: list[tuple[str, int, str, str]] = []
            inducing_meta: dict[str, tuple[int, str, str]] = {}

            for line in log_lines:
                parts = line.split("|", 3)
                if len(parts) < 4:
                    continue
                sha, ts_s, email, subj = parts
                if sha in window_shas or sha in fix_shas:
                    continue
                window_shas.add(sha)
                ts_val = int(ts_s)
                if sha in v2_inducing_shas:
                    inducing_meta[sha] = (ts_val, email, subj)
                else:
                    clean_pool.append((sha, ts_val, email, subj))

            for sha in sorted(v2_inducing_shas - window_shas):
                meta = subprocess.run(
                    ["git", "--git-dir", str(tmp_bare), "show", "-s", "--format=%H|%ct|%ae|%s", sha],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                )
                if meta.returncode == 0 and "|" in meta.stdout:
                    s, ts_s, email, subj = meta.stdout.strip().split("|", 3)
                    inducing_meta[s] = (int(ts_s), email, subj)

            # Sample clean commits uniformly across window (~4x inducing count, capped cleanly)
            target_clean = min(len(clean_pool), max(80, len(inducing_meta) * 4, 150))
            if target_clean > 0 and len(clean_pool) > target_clean:
                step = len(clean_pool) / target_clean
                sampled_clean = [clean_pool[int(i * step)] for i in range(target_clean)]
            else:
                sampled_clean = clean_pool

            # Collect full repo past-only history counts for all v2 target SHAs
            target_shas = set(inducing_meta.keys()) | {s[0] for s in sampled_clean}
            full_hist = _compute_full_repo_history_counts(tmp_bare, target_shas)

            # Also inspect dropped & added SHAs vs original v1 saved parquet
            v1_saved = v1_buggy_by_proj.get(pid, set())
            dropped_shas = sorted(v1_saved - v2_inducing_shas)
            added_shas = sorted(v2_inducing_shas - v1_saved)
            kept_shas = sorted(v1_saved & v2_inducing_shas)

            def _summarize_sha(sha: str) -> dict[str, object]:
                meta = subprocess.run(
                    ["git", "--git-dir", str(tmp_bare), "show", "-s", "--format=%ct|%s", sha],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                )
                subj = meta.stdout.strip().split("|", 1)[1] if meta.returncode == 0 and "|" in meta.stdout else ""
                hp = _has_parent(tmp_bare, sha)
                ns = _get_commit_numstat(tmp_bare, sha, hp)
                return {
                    "project": pid,
                    "sha": sha[:12],
                    "subject": subj[:90],
                    "files": int(ns["num_files_changed"]),  # type: ignore[arg-type]
                    "total_churn": int(ns["total_churn"]),  # type: ignore[arg-type]
                    "bugs_v1": sorted(set(bugs_by_sha_v1.get(sha, []))),
                    "bugs_v2": sorted(set(bugs_by_sha_v2.get(sha, []))),
                }

            for s in dropped_shas[:2]:
                dropped_examples.append(_summarize_sha(s))
            for s in added_shas[:2]:
                added_examples.append(_summarize_sha(s))
            for s in kept_shas[:2]:
                kept_examples.append(_summarize_sha(s))

            empty_dropped_clean = 0
            empty_dropped_buggy = 0
            proj_rows: list[dict[str, object]] = []

            def _build_row(sha: str, ts_val: int, email: str, subj: str, is_buggy: int) -> dict[str, object] | None:
                hp = _has_parent(tmp_bare, sha)
                ns = _get_commit_numstat(tmp_bare, sha, hp)
                num_files = int(ns["num_files_changed"])  # type: ignore[arg-type]
                total_churn = float(ns["total_churn"])  # type: ignore[arg-type]
                if num_files == 0 or total_churn == 0.0:
                    return None
                n_hunks = _count_hunks_untruncated(tmp_bare, sha, hp)
                fh = full_hist.get(
                    sha,
                    {
                        "repo_prior_max_file_commits": 0.0,
                        "repo_prior_mean_file_commits": 0.0,
                        "repo_prior_author_commits": 0.0,
                    },
                )
                is_bulk = int(num_files >= BULK_FILES_THRESHOLD or total_churn >= BULK_CHURN_THRESHOLD)
                return {
                    "project": pid,
                    "sha": sha,
                    "committed_ts": ts_val,
                    "author_email": email,
                    "subject": subj,
                    "is_buggy_commit": is_buggy,
                    "earliest_fixed_ts": int(earliest_fixed_ts_map.get(sha, -1)) if is_buggy else -1,
                    "lines_added": float(ns["lines_added"]),  # type: ignore[arg-type]
                    "lines_deleted": float(ns["lines_deleted"]),  # type: ignore[arg-type]
                    "total_churn": total_churn,
                    "num_files_changed": float(num_files),
                    "num_java_files_changed": float(ns["num_java_files_changed"]),  # type: ignore[arg-type]
                    "num_prod_java_files_changed": float(ns["num_prod_java_files_changed"]),  # type: ignore[arg-type]
                    "num_test_files_changed": float(ns["num_test_files_changed"]),  # type: ignore[arg-type]
                    "num_hunks": float(n_hunks),
                    "max_file_churn": float(ns["max_file_churn"]),  # type: ignore[arg-type]
                    "change_entropy": float(ns["change_entropy"]),  # type: ignore[arg-type]
                    "add_delete_ratio": float(ns["add_delete_ratio"]),  # type: ignore[arg-type]
                    "touched_files_json": json.dumps(list(ns["touched_files"])),  # type: ignore[arg-type]
                    "is_bulk_commit": is_bulk,
                    "in_v1_buggy": int(sha in v1_saved),
                    "repo_prior_max_file_commits": fh["repo_prior_max_file_commits"],
                    "repo_prior_mean_file_commits": fh["repo_prior_mean_file_commits"],
                    "repo_prior_author_commits": fh["repo_prior_author_commits"],
                }

            for sha, (ts_val, email, subj) in inducing_meta.items():
                r = _build_row(sha, ts_val, email, subj, 1)
                if r is None:
                    empty_dropped_buggy += 1
                else:
                    proj_rows.append(r)

            for sha, ts_val, email, subj in sampled_clean:
                r = _build_row(sha, ts_val, email, subj, 0)
                if r is None:
                    empty_dropped_clean += 1
                else:
                    proj_rows.append(r)

            all_v2_rows.extend(proj_rows)
            p_df = pd.DataFrame(proj_rows)
            union_sz = len(v1_saved | v2_inducing_shas)
            project_audits[pid] = {
                "n_bugs_in_trace": int(len(bt_df)),
                "n_bugs_with_zero_v2_blame_targets": int(n_bugs_with_zero_v2_targets),
                "total_repo_commits_in_window": int(len(window_shas)),
                "natural_base_rate": float(len(v2_inducing_shas & window_shas) / max(len(window_shas), 1)),
                "v1_buggy_count": int(len(v1_saved)),
                "v2_buggy_count_raw": int(len(v2_inducing_shas)),
                "v2_buggy_count_kept_nonempty": int(p_df["is_buggy_commit"].sum()),
                "v2_clean_count_kept_nonempty": int((p_df["is_buggy_commit"] == 0).sum()),
                "dropped_from_v1": int(len(dropped_shas)),
                "added_in_v2": int(len(added_shas)),
                "kept_both": int(len(kept_shas)),
                "jaccard_v1_v2": float(len(kept_shas) / union_sz) if union_sz > 0 else 1.0,
                "empty_dropped_buggy": int(empty_dropped_buggy),
                "empty_dropped_clean": int(empty_dropped_clean),
                "buggy_median_churn": float(p_df.loc[p_df["is_buggy_commit"] == 1, "total_churn"].median()),
                "clean_median_churn": float(p_df.loc[p_df["is_buggy_commit"] == 0, "total_churn"].median()),
                "buggy_bulk_share": float(p_df.loc[p_df["is_buggy_commit"] == 1, "is_bulk_commit"].mean()),
                "clean_bulk_share": float(p_df.loc[p_df["is_buggy_commit"] == 0, "is_bulk_commit"].mean()),
            }
            print(
                f"[{pid}] v1={len(v1_saved)} v2={len(v2_inducing_shas)} (drop={len(dropped_shas)}, add={len(added_shas)}, "
                f"empty_drop={empty_dropped_buggy}/{empty_dropped_clean}) | med_churn B={project_audits[pid]['buggy_median_churn']:.0f} "
                f"C={project_audits[pid]['clean_median_churn']:.0f} | nat_rate={project_audits[pid]['natural_base_rate']:.3%}",
                flush=True,
            )
        finally:
            shutil.rmtree(tmp_bare, ignore_errors=True)

    v2_df = pd.DataFrame(all_v2_rows)
    out_pq = trace_dir / "szz_commits_v2.parquet"
    v2_df.to_parquet(out_pq, index=False)

    buggy_churn = v2_df.loc[v2_df["is_buggy_commit"] == 1, "total_churn"]
    clean_churn = v2_df.loc[v2_df["is_buggy_commit"] == 0, "total_churn"]
    audit_payload = {
        "v1_total_rows": int(len(v1_df)),
        "v1_total_buggy": int(v1_df["is_buggy_commit"].sum()),
        "v2_total_rows": int(len(v2_df)),
        "v2_total_buggy": int(v2_df["is_buggy_commit"].sum()),
        "v2_total_clean": int((v2_df["is_buggy_commit"] == 0).sum()),
        "v2_positive_rate": float(v2_df["is_buggy_commit"].mean()),
        "v2_buggy_median_churn": float(buggy_churn.median()),
        "v2_clean_median_churn": float(clean_churn.median()),
        "v2_size_confound_ratio": float(buggy_churn.median() / max(clean_churn.median(), 1.0)),
        "v2_buggy_bulk_count": int(v2_df.loc[v2_df["is_buggy_commit"] == 1, "is_bulk_commit"].sum()),
        "v2_clean_bulk_count": int(v2_df.loc[v2_df["is_buggy_commit"] == 0, "is_bulk_commit"].sum()),
        "v2_bulk_thresholds": {"files": BULK_FILES_THRESHOLD, "total_churn": BULK_CHURN_THRESHOLD},
        "projects": project_audits,
        "dropped_examples": dropped_examples,
        "added_examples": added_examples,
        "kept_examples": kept_examples,
    }
    audit_out = REPO_ROOT / "experiments" / "results" / "szz_v1_vs_v2_audit.json"
    audit_out.parent.mkdir(parents=True, exist_ok=True)
    audit_out.write_text(json.dumps(audit_payload, indent=2), encoding="utf-8")
    print(f"\nSaved SZZ v2 dataset -> {out_pq}")
    print(f"Saved v1-vs-v2 audit -> {audit_out}")


if __name__ == "__main__":
    main()

