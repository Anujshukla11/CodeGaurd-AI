"""Shared classification, probability calibration, and reliability metrics."""

from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_reliability_bins(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> list[dict[str, float | int]]:
    """Compute fixed-width calibration bins over [0, 1] for reliability diagrams."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    if y_t.shape != y_p.shape:
        raise ValueError(f"Shape mismatch: y_true={y_t.shape}, y_prob={y_p.shape}")
    if len(y_t) == 0:
        raise ValueError("Cannot compute calibration bins on empty arrays.")

    edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins: list[dict[str, float | int]] = []
    for idx in range(n_bins):
        lo, hi = edges[idx], edges[idx + 1]
        if idx == n_bins - 1:
            mask = (y_p >= lo) & (y_p <= hi)
        else:
            mask = (y_p >= lo) & (y_p < hi)
        count = int(mask.sum())
        if count > 0:
            bins.append(
                {
                    "bin_lower": float(lo),
                    "bin_upper": float(hi),
                    "count": count,
                    "mean_confidence": float(y_p[mask].mean()),
                    "empirical_accuracy": float(y_t[mask].mean()),
                }
            )
    return bins


def expected_calibration_error(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 10,
) -> float:
    """Compute Expected Calibration Error (ECE) using uniform [0, 1] probability bins."""
    n = len(y_true)
    bins = compute_reliability_bins(y_true, y_prob, n_bins=n_bins)
    ece = sum(
        (b["count"] / n) * abs(float(b["empirical_accuracy"]) - float(b["mean_confidence"]))
        for b in bins
    )
    return float(ece)


def find_optimal_f1_threshold(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    grid_size: int = 99,
) -> float:
    """Select probability threshold maximizing F1 score strictly on validation/OOF predictions."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.asarray(y_prob, dtype=float)
    best_thr = 0.5
    best_f1 = -1.0
    for thr in np.linspace(0.01, 0.99, grid_size):
        preds = (y_p >= thr).astype(int)
        score = float(f1_score(y_t, preds, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_thr = float(thr)
    return best_thr


def classification_and_calibration_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float = 0.5,
    n_bins: int = 10,
) -> dict[str, float]:
    """Compute discrimination and calibration metrics for binary risk/flakiness models."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    preds = (y_p >= threshold).astype(int)

    has_both_classes = len(np.unique(y_t)) == 2
    pr_auc = float(average_precision_score(y_t, y_p)) if has_both_classes else float("nan")
    roc_auc = float(roc_auc_score(y_t, y_p)) if has_both_classes else float("nan")

    return {
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "brier_score": float(brier_score_loss(y_t, y_p)),
        "ece": expected_calibration_error(y_t, y_p, n_bins=n_bins),
        "precision": float(precision_score(y_t, preds, zero_division=0)),
        "recall": float(recall_score(y_t, preds, zero_division=0)),
        "f1": float(f1_score(y_t, preds, zero_division=0)),
        "positive_rate": float(y_t.mean()),
        "mean_predicted_prob": float(y_p.mean()),
        "threshold": float(threshold),
    }

