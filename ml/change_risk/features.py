"""Leak-free Git diff and strictly chronological commit-history features for R(c)."""

from __future__ import annotations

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
) -> pd.DataFrame:
    """Build a commit-level feature table enforcing strict past-only history (`t < committed_ts`).

    Expects columns: `project`, `sha`, `committed_ts`, `diff_unified`, `is_buggy_commit`,
    and optionally `author_email`.
    """
    required = {"project", "sha", "committed_ts", "diff_unified", "is_buggy_commit"}
    missing = required - set(commits_df.columns)
    if missing:
        raise ValueError(f"Missing required commit columns: {sorted(missing)}")

    df = commits_df.copy()
    df["committed_ts"] = df["committed_ts"].astype(int)
    df = df.sort_values(["project", "committed_ts", "sha"], kind="mergesort").reset_index(drop=True)

    rows: list[dict[str, object]] = []
    # State tracked strictly per project across commits with strictly smaller timestamps
    for project_id, proj_df in df.groupby("project", sort=False):
        file_commit_counts: dict[str, int] = {}
        file_buggy_counts: dict[str, int] = {}
        author_counts: dict[str, int] = {}

        # Buffer updates per unique timestamp so commits sharing identical seconds cannot see each other
        for ts_val, ts_group in proj_df.groupby("committed_ts", sort=True):
            pending_updates: list[tuple[list[str], int, str]] = []
            for _, row in ts_group.iterrows():
                diff_txt = str(row["diff_unified"] or "")
                feats = extract_diff_features(diff_txt)
                changed = parse_unified_diff(diff_txt)
                touched_files = [cf.path for cf in changed]
                author = str(row.get("author_email") or "")

                if include_history:
                    if touched_files:
                        counts = [file_commit_counts.get(fp, 0) for fp in touched_files]
                        buggy_counts = [file_buggy_counts.get(fp, 0) for fp in touched_files]
                        feats["prior_max_file_commits"] = float(max(counts))
                        feats["prior_mean_file_commits"] = float(sum(counts) / len(counts))
                        feats["prior_buggy_file_commits"] = float(sum(buggy_counts))
                    else:
                        feats["prior_max_file_commits"] = 0.0
                        feats["prior_mean_file_commits"] = 0.0
                        feats["prior_buggy_file_commits"] = 0.0
                    feats["prior_author_commits"] = float(author_counts.get(author, 0))

                rows.append(
                    {
                        "project": project_id,
                        "sha": str(row["sha"]),
                        "committed_ts": int(ts_val),
                        "is_buggy_commit": int(row["is_buggy_commit"]),
                        **feats,
                    }
                )
                pending_updates.append((touched_files, int(row["is_buggy_commit"]), author))

            # Commit history updates ONLY AFTER all commits at `ts_val` are featurized
            if include_history:
                for touched_files, is_buggy, author in pending_updates:
                    for fp in touched_files:
                        file_commit_counts[fp] = file_commit_counts.get(fp, 0) + 1
                        if is_buggy == 1:
                            file_buggy_counts[fp] = file_buggy_counts.get(fp, 0) + 1
                    if author:
                        author_counts[author] = author_counts.get(author, 0) + 1

    return pd.DataFrame(rows)
