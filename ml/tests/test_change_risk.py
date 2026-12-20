"""Unit tests for ml.change_risk feature extraction and leak-free evaluation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.change_risk import (
    COMMIT_HISTORY_FEATURE_COLUMNS,
    DIFF_FEATURE_COLUMNS,
    HISTORY_FEATURE_COLUMNS,
    bootstrap_pr_auc_delta_ci,
    build_commit_feature_table,
    evaluate_chronological_split,
    evaluate_cross_project_risk,
    evaluate_per_project_chronological,
    extract_diff_features,
)


def test_extract_diff_features_counts_prod_test_and_entropy() -> None:
    diff_text = "\n".join(
        [
            "diff --git a/src/main/java/A.java b/src/main/java/A.java",
            "--- a/src/main/java/A.java",
            "+++ b/src/main/java/A.java",
            "@@ -1 +1,2 @@",
            "-int x = 1;",
            "+int x = 2;",
            "+int y = 3;",
            "diff --git a/src/test/java/ATest.java b/src/test/java/ATest.java",
            "--- a/src/test/java/ATest.java",
            "+++ b/src/test/java/ATest.java",
            "@@ -1 +1 @@",
            "-assertTrue(false);",
            "+assertTrue(true);",
        ]
    )
    feats = extract_diff_features(diff_text)
    assert feats["lines_added"] == 3.0
    assert feats["lines_deleted"] == 2.0
    assert feats["total_churn"] == 5.0
    assert feats["num_prod_java_files_changed"] == 1.0
    assert feats["num_test_files_changed"] == 1.0
    assert feats["change_entropy"] > 0.0


def test_build_commit_feature_table_blocks_same_timestamp_and_future_leakage() -> None:
    diff_a = "diff --git a/src/A.java b/src/A.java\n--- a/src/A.java\n+++ b/src/A.java\n@@ -1 +1 @@\n-a\n+b\n"
    commits = pd.DataFrame(
        [
            {"project": "P1", "sha": "s3", "committed_ts": 600, "earliest_fixed_ts": -1, "author_email": "d@x", "is_buggy_commit": 0, "diff_unified": diff_a},
            {"project": "P1", "sha": "s1a", "committed_ts": 100, "earliest_fixed_ts": 500, "author_email": "d@x", "is_buggy_commit": 1, "diff_unified": diff_a},
            {"project": "P1", "sha": "s1b", "committed_ts": 100, "earliest_fixed_ts": -1, "author_email": "d@x", "is_buggy_commit": 0, "diff_unified": diff_a},
            {"project": "P1", "sha": "s2", "committed_ts": 200, "earliest_fixed_ts": -1, "author_email": "d@x", "is_buggy_commit": 0, "diff_unified": diff_a},
        ]
    )
    # Without label_available_ts_col, buggy history MUST raise ValueError (ISS-002)
    with pytest.raises(ValueError, match="Verification-latency guard"):
        build_commit_feature_table(commits, include_history=True, include_buggy_history=True)

    # Commit-only history succeeds without any label_available_ts_col
    tbl_no_bug = build_commit_feature_table(commits, include_history=True, include_buggy_history=False)
    assert "prior_buggy_file_commits" not in tbl_no_bug.columns
    assert all(c in tbl_no_bug.columns for c in COMMIT_HISTORY_FEATURE_COLUMNS)

    tbl = build_commit_feature_table(
        commits,
        include_history=True,
        include_buggy_history=True,
        label_available_ts_col="earliest_fixed_ts",
    )
    # Ordered chronologically: s1a (100), s1b (100), s2 (200), s3 (600)
    assert list(tbl["sha"]) == ["s1a", "s1b", "s2", "s3"]
    # Neither s1a nor s1b at ts=100 can see each other or future commits
    assert tbl.loc[0, "prior_max_file_commits"] == 0.0
    assert tbl.loc[1, "prior_max_file_commits"] == 0.0
    # s2 at ts=200 sees both ts=100 commits, BUT s1a wasn't fixed until ts=500 -> MUST see 0 buggy!
    assert tbl.loc[2, "prior_max_file_commits"] == 2.0
    assert tbl.loc[2, "prior_buggy_file_commits"] == 0.0
    # s3 at ts=600 is strictly after earliest_fixed_ts=500 -> NOW sees 1 known buggy commit!
    assert tbl.loc[3, "prior_max_file_commits"] == 3.0
    assert tbl.loc[3, "prior_buggy_file_commits"] == 1.0


def test_build_commit_feature_table_same_second_fix_not_visible_and_precomputed_numstat() -> None:
    diff_a = "diff --git a/src/A.java b/src/A.java\n--- a/src/A.java\n+++ b/src/A.java\n@@ -1 +1 @@\n-a\n+b\n"
    commits = pd.DataFrame(
        [
            {"project": "P1", "sha": "s1", "committed_ts": 100, "earliest_fixed_ts": 200, "author_email": "a@x", "is_buggy_commit": 1, "diff_unified": diff_a},
            {"project": "P1", "sha": "s2_exact_fix_ts", "committed_ts": 200, "earliest_fixed_ts": -1, "author_email": "a@x", "is_buggy_commit": 0, "diff_unified": diff_a},
            {"project": "P1", "sha": "s3_after", "committed_ts": 201, "earliest_fixed_ts": -1, "author_email": "a@x", "is_buggy_commit": 0, "diff_unified": diff_a},
        ]
    )
    tbl = build_commit_feature_table(
        commits, include_history=True, include_buggy_history=True, label_available_ts_col="earliest_fixed_ts"
    )
    # Strict `<` inequality blocks same-second visibility at ts=200
    assert tbl.loc[1, "prior_buggy_file_commits"] == 0.0
    assert tbl.loc[2, "prior_buggy_file_commits"] == 1.0


def test_chronological_per_project_bootstrap_and_cross_project_risk_pipelines() -> None:
    rng = np.random.default_rng(42)
    n = 120
    churn = rng.integers(1, 100, size=n).astype(float)
    entropy = rng.uniform(0.0, 2.0, size=n)
    probs = 1.0 / (1.0 + np.exp(-(0.05 * churn + 0.8 * entropy - 3.2)))
    y = (rng.uniform(0, 1, size=n) < probs).astype(int)
    ts = np.arange(1000, 1000 + n)
    groups = np.array([f"Proj{i % 4}" for i in range(n)])

    X = pd.DataFrame(
        {
            **{col: 0.0 for col in DIFF_FEATURE_COLUMNS},
            **{col: 0.0 for col in HISTORY_FEATURE_COLUMNS},
            "total_churn": churn,
            "change_entropy": entropy,
        }
    )

    h_res = evaluate_chronological_split(X, y, ts, model_name="churn_heuristic", train_fraction=0.7)
    lr_res = evaluate_chronological_split(
        X, y, ts, model_name="logistic_regression", calibration_method="sigmoid", train_fraction=0.7
    )
    cp_res = evaluate_cross_project_risk(
        X, y, groups, model_name="random_forest", calibration_method="none", n_splits=4
    )
    pp_res = evaluate_per_project_chronological(
        X, y, ts, groups, model_name="logistic_regression", train_fraction=0.7
    )
    ci = bootstrap_pr_auc_delta_ci(
        lr_res.test_labels, lr_res.test_probabilities, h_res.test_probabilities, n_boot=200, seed=42
    )

    assert h_res.n_train + h_res.n_test == n
    assert 0.0 <= lr_res.metrics["pr_auc"] <= 1.0
    assert 0.0 <= lr_res.metrics["brier_score"] <= 1.0
    assert "fold_mean_pr_auc" in cp_res.metrics
    assert len(pp_res) == 4
    assert all(r.split_strategy == "per_project_chronological" for r in pp_res.values())
    assert ci["ci_low"] <= ci["delta"] <= ci["ci_high"]
    with pytest.raises(ValueError):
        evaluate_chronological_split(X, y, np.ones(n, dtype=int))

