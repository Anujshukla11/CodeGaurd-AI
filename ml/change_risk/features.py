"""Leak-free Git diff and strictly chronological commit-history features for R(c)."""

from __future__ import annotations

import json
import math

import pandas as pd

from repository_analyzer.git_diff import parse_unified_diff

DIFF_FEATURE_COLUMNS: tuple[str, ...] = (
    "lines_added",
    "lines_deleted",
    "total_churn",
    "num_files_changed",
    "num_java_files_changed",
    "num_prod_java_files_changed",
    "num_test_files_changed",
    "num_hunks",
    "max_file_churn",
    "change_entropy",
    "add_delete_ratio",
)

COMMIT_HISTORY_FEATURE_COLUMNS: tuple[str, ...] = (
    "prior_max_file_commits",
    "prior_mean_file_commits",
    "prior_author_commits",
)

HISTORY_FEATURE_COLUMNS: tuple[str, ...] = (
    "prior_max_file_commits",
    "prior_mean_file_commits",
    "prior_buggy_file_commits",
    "prior_author_commits",
)


def _is_test_java_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return norm.endswith(".java") and (
        "/src/test/" in f"/{norm}"
        or norm.endswith(("Test.java", "Tests.java", "TestCase.java", "IT.java"))
    )


def extract_diff_features(diff_text: str) -> dict[str, float]:
    """Compute JIT defect-prediction size and diffusion metrics from a unified diff."""
    changed_files = parse_unified_diff(diff_text or "")
    if not changed_files:
        return {col: 0.0 for col in DIFF_FEATURE_COLUMNS}

    lines_added = 0
    lines_deleted = 0
    num_java = 0
    num_test_java = 0
    num_prod_java = 0
    num_hunks = 0
    per_file_churn: list[int] = []

    for cf in changed_files:
        lines_added += cf.additions
        lines_deleted += cf.deletions
        num_hunks += len(cf.hunks)
        churn = cf.additions + cf.deletions
        if churn > 0:
            per_file_churn.append(churn)
        if cf.is_java:
            num_java += 1
            if _is_test_java_path(cf.path):
                num_test_java += 1
            else:
                num_prod_java += 1

    total_churn = lines_added + lines_deleted
    max_file_churn = max(per_file_churn) if per_file_churn else 0

    # Shannon diffusion entropy over file churn proportions (Kamei et al., 2013)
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
        "num_files_changed": float(len(changed_files)),
        "num_java_files_changed": float(num_java),
        "num_prod_java_files_changed": float(num_prod_java),
        "num_test_files_changed": float(num_test_java),
        "num_hunks": float(num_hunks),
        "max_file_churn": float(max_file_churn),
        "change_entropy": float(entropy),
        "add_delete_ratio": float(lines_added / max(lines_deleted, 1)),
    }


def build_commit_feature_table(
    commits_df: pd.DataFrame,
    include_history: bool = True,
    include_buggy_history: bool = True,
    label_available_ts_col: str | None = None,
) -> pd.DataFrame:
    """Build a commit-level feature table enforcing strict past-only AND verification-latency rules.

    Guarantees (`ISS-002`):
    - File and author commit counts strictly include commits with `committed_ts < current_ts`.
    - Historical buggy-file counts (`prior_buggy_file_commits`) ONLY become visible at commits
      strictly AFTER the bug fix/discovery timestamp (`label_available_ts < current_ts`).
      If `include_buggy_history=True`, `label_available_ts_col` MUST be supplied explicitly so
      future defect labels can never silently leak into earlier predictions.
    - If untruncated `numstat` columns (e.g., `lines_added`, `touched_files_json`) are present in
      `commits_df`, they are used directly instead of re-parsing `diff_unified`.
    """
    required = {"project", "sha", "committed_ts", "is_buggy_commit"}
    has_precomputed_diff = all(c in commits_df.columns for c in DIFF_FEATURE_COLUMNS)
    if not has_precomputed_diff:
        required.add("diff_unified")
    missing = required - set(commits_df.columns)
    if missing:
        raise ValueError(f"Missing required commit columns: {sorted(missing)}")

    if include_history and include_buggy_history:
        if not label_available_ts_col or label_available_ts_col not in commits_df.columns:
            raise ValueError(
                "Verification-latency guard (ISS-002): `label_available_ts_col` must reference "
                "a valid bug-fix/discovery timestamp column whenever include_buggy_history=True "
                "(or set include_buggy_history=False)."
            )

    df = commits_df.copy()
    df["committed_ts"] = df["committed_ts"].astype(int)
    df = df.sort_values(["project", "committed_ts", "sha"], kind="mergesort").reset_index(drop=True)

    rows: list[dict[str, object]] = []
    for project_id, proj_df in df.groupby("project", sort=False):
        file_commit_counts: dict[str, int] = {}
        file_buggy_counts: dict[str, int] = {}
        author_counts: dict[str, int] = {}
        # Queue of (label_available_ts, touched_files) waiting to become observable
        pending_bug_discoveries: list[tuple[int, list[str]]] = []

        for ts_val, ts_group in proj_df.groupby("committed_ts", sort=True):
            # Activate ONLY bug discoveries strictly prior to `ts_val`
            if include_history and include_buggy_history and pending_bug_discoveries:
                still_pending: list[tuple[int, list[str]]] = []
                for avail_ts, b_files in pending_bug_discoveries:
                    if avail_ts < ts_val:
                        for fp in b_files:
                            file_buggy_counts[fp] = file_buggy_counts.get(fp, 0) + 1
                    else:
                        still_pending.append((avail_ts, b_files))
                pending_bug_discoveries = still_pending

            pending_commit_updates: list[tuple[list[str], str]] = []
            for _, row in ts_group.iterrows():
                if has_precomputed_diff:
                    feats = {col: float(row[col]) for col in DIFF_FEATURE_COLUMNS}
                else:
                    feats = extract_diff_features(str(row["diff_unified"] or ""))

                if "touched_files_json" in df.columns and pd.notna(row["touched_files_json"]):
                    touched_files = [str(p) for p in json.loads(str(row["touched_files_json"]))]
                elif "diff_unified" in df.columns:
                    touched_files = [cf.path for cf in parse_unified_diff(str(row["diff_unified"] or ""))]
                else:
                    touched_files = []
                author = str(row.get("author_email") or "")

                if include_history:
                    if touched_files:
                        counts = [file_commit_counts.get(fp, 0) for fp in touched_files]
                        feats["prior_max_file_commits"] = float(max(counts))
                        feats["prior_mean_file_commits"] = float(sum(counts) / len(counts))
                    else:
                        feats["prior_max_file_commits"] = 0.0
                        feats["prior_mean_file_commits"] = 0.0
                    feats["prior_author_commits"] = float(author_counts.get(author, 0))
                    if include_buggy_history:
                        buggy_counts = [file_buggy_counts.get(fp, 0) for fp in touched_files]
                        feats["prior_buggy_file_commits"] = float(sum(buggy_counts))

                rows.append(
                    {
                        "project": project_id,
                        "sha": str(row["sha"]),
                        "committed_ts": int(ts_val),
                        "is_buggy_commit": int(row["is_buggy_commit"]),
                        **feats,
                    }
                )
                pending_commit_updates.append((touched_files, author))
                if include_history and include_buggy_history and int(row["is_buggy_commit"]) == 1:
                    raw_avail = row[label_available_ts_col]  # type: ignore[index]
                    if pd.notna(raw_avail):
                        avail_ts = int(raw_avail)
                        if avail_ts > 0:
                            pending_bug_discoveries.append((avail_ts, touched_files))

            # Commit/author history updates become visible ONLY to timestamps strictly > `ts_val`
            if include_history:
                for touched_files, author in pending_commit_updates:
                    for fp in touched_files:
                        file_commit_counts[fp] = file_commit_counts.get(fp, 0) + 1
                    if author:
                        author_counts[author] = author_counts.get(author, 0) + 1

    return pd.DataFrame(rows)

