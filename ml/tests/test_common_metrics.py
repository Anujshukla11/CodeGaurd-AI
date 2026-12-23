"""Unit tests for ml.common.metrics."""

from __future__ import annotations

import numpy as np
import pytest

from ml.common.metrics import (
    classification_and_calibration_metrics,
    compute_reliability_bins,
    expected_calibration_error,
    find_optimal_f1_threshold,
)


def test_perfectly_calibrated_predictions_yield_zero_ece() -> None:
    y_true = np.array([0, 0, 1, 1])
    y_prob = np.array([0.0, 0.0, 1.0, 1.0])
    ece = expected_calibration_error(y_true, y_prob, n_bins=5)
    assert ece == pytest.approx(0.0)
    metrics = classification_and_calibration_metrics(y_true, y_prob)
    assert metrics["pr_auc"] == pytest.approx(1.0)
    assert metrics["brier_score"] == pytest.approx(0.0)
    assert metrics["f1"] == pytest.approx(1.0)


def test_ece_detects_overconfidence() -> None:
    y_true = np.array([1, 0, 0, 0])
    y_prob = np.array([0.95, 0.95, 0.95, 0.95])
    # All samples in [0.8, 1.0] bin with mean confidence 0.95 and accuracy 0.25 -> ECE = 0.70
    ece = expected_calibration_error(y_true, y_prob, n_bins=5)
    assert ece == pytest.approx(0.70)


def test_find_optimal_f1_threshold_and_validation() -> None:
    y_true = np.array([0, 0, 0, 1, 1])
    y_prob = np.array([0.05, 0.10, 0.15, 0.30, 0.80])
    thr = find_optimal_f1_threshold(y_true, y_prob)
    assert 0.15 < thr <= 0.30

    with pytest.raises(ValueError):
        compute_reliability_bins(np.array([]), np.array([]))
    with pytest.raises(ValueError):
        compute_reliability_bins(np.array([0, 1]), np.array([0.5]))


def test_paired_comparison_stats_and_holm_adjustment() -> None:
    from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats

    a = [0.8, 0.9, 0.7, 0.85, 0.95, 0.75, 0.88, 0.92]
    b = [0.5, 0.6, 0.6, 0.55, 0.65, 0.50, 0.60, 0.62]
    st = paired_comparison_stats(a, b, n_boot=500, seed=42, resample_unit="bug_instance")
    assert st["n_pairs"] == 8
    assert st["n_nonzero"] == 8
    assert st["mean_diff"] > 0.2
    assert st["ci_low"] <= st["mean_diff"] <= st["ci_high"]
    assert st["wilcoxon_p"] < 0.02
    assert st["rank_biserial_r"] == pytest.approx(1.0)

    # All-zero differences handled cleanly without crashing
    st_zero = paired_comparison_stats(b, b, n_boot=100, seed=42)
    assert st_zero["n_nonzero"] == 0
    assert st_zero["wilcoxon_p"] is None

    # Holm-Bonferroni: [0.01, 0.04, 0.20] -> [0.03, 0.08, 0.20]
    adj = holm_bonferroni_adjust([0.01, 0.04, 0.20, None])
    assert adj[0] == pytest.approx(0.03)
    assert adj[1] == pytest.approx(0.08)
    assert adj[2] == pytest.approx(0.20)
    assert adj[3] is None

