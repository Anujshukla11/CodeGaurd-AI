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

