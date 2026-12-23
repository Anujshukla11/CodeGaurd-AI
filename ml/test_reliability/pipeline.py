"""Leak-free GroupKFold training, probability calibration, and evaluation for Q(t)."""

from __future__ import annotations

from dataclasses import dataclass
import logging

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.base import BaseEstimator, clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, log_loss, precision_score, recall_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.common.metrics import (
    classification_and_calibration_metrics,
    compute_reliability_bins,
    find_optimal_f1_threshold,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReliabilityExperimentResult:
    """Pooled and per-fold evaluation results for one model + calibration variant."""

    model_name: str
    calibration_method: str
    feature_set: str
    n_samples: int
    n_projects: int
    n_folds: int
    pooled_metrics_at_05: dict[str, float]
    pooled_metrics_at_oof_thr: dict[str, float]
    fold_metrics_at_05: tuple[dict[str, float | str], ...]
    reliability_bins: tuple[dict[str, float | int], ...]
    oof_flaky_probs: np.ndarray
    oof_reliability_scores: np.ndarray
    oof_true_labels: np.ndarray


class ReliabilityModelBundle:
    """Fitted flakiness estimator providing calibrated reliability Q(t) = 1 - P(flaky)."""

    def __init__(
        self,
        estimator: BaseEstimator,
        feature_columns: tuple[str, ...],
        threshold: float = 0.5,
    ) -> None:
        self.estimator = estimator
        self.feature_columns = feature_columns
        self.threshold = threshold

    def predict_flaky_proba(self, X: pd.DataFrame) -> np.ndarray:
        """Return calibrated probability that each test is flaky in [0, 1]."""
        probs = self.estimator.predict_proba(X[list(self.feature_columns)])[:, 1]
        return np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)

    def predict_reliability(self, X: pd.DataFrame) -> np.ndarray:
        """Return test reliability Q(t) = 1 - P(flaky) in [0, 1]."""
        return 1.0 - self.predict_flaky_proba(X)


def build_reliability_estimator(
    model_name: str,
    random_state: int = 42,
    class_weight: str | None = None,
) -> BaseEstimator:
    """Construct a scikit-learn pipeline with median imputation + missingness indicators."""
    imputer = SimpleImputer(strategy="median", add_indicator=True)

    if model_name == "dummy_prior":
        return Pipeline([("imputer", imputer), ("clf", DummyClassifier(strategy="prior"))])

    if model_name == "logistic_regression":
        return Pipeline(
            [
                ("imputer", imputer),
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        C=1.0,
                        max_iter=1000,
                        class_weight=class_weight,
                        random_state=random_state,
                    ),
                ),
            ]
        )

    if model_name == "random_forest":
        return Pipeline(
            [
                ("imputer", imputer),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=150,
                        max_depth=12,
                        min_samples_leaf=5,
                        class_weight=class_weight,
                        random_state=random_state,
                        n_jobs=1,
                    ),
                ),
            ]
        )

    if model_name == "hist_gbdt":
        return Pipeline(
            [
                ("imputer", imputer),
                (
                    "clf",
                    HistGradientBoostingClassifier(
                        max_iter=150,
                        max_depth=6,
                        learning_rate=0.05,
                        min_samples_leaf=20,
                        class_weight=class_weight,
                        random_state=random_state,
                    ),
                ),
            ]
        )

    raise ValueError(
        f"Unsupported model_name '{model_name}'. Choose from: "
        "dummy_prior, logistic_regression, random_forest, hist_gbdt"
    )


def fit_temperature_scaler(raw_probs: np.ndarray, y_true: np.ndarray, eps: float = 1e-6) -> float:
    """Fit 1-parameter temperature `T > 0` minimizing binary log-loss on `sigmoid(logit(p)/T)`."""
    y_t = np.asarray(y_true, dtype=int)
    if len(np.unique(y_t)) < 2:
        return 1.0
    clipped = np.clip(np.asarray(raw_probs, dtype=float), eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped))

    def _objective(log_t: float) -> float:
        temp = float(np.exp(log_t))
        scaled = 1.0 / (1.0 + np.exp(-np.clip(logits / temp, -30.0, 30.0)))
        scaled = np.clip(scaled, eps, 1.0 - eps)
        return float(log_loss(y_t, scaled, labels=[0, 1]))

    res = minimize_scalar(_objective, bounds=(-2.5, 3.0), method="bounded")
    return float(np.exp(res.x))


def apply_temperature_scaler(raw_probs: np.ndarray, temperature: float, eps: float = 1e-6) -> np.ndarray:
    """Apply fitted temperature `T > 0` to probabilities strictly preserving rank order."""
    clipped = np.clip(np.asarray(raw_probs, dtype=float), eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped))
    temp = max(float(temperature), 1e-3)
    return np.clip(1.0 / (1.0 + np.exp(-np.clip(logits / temp, -30.0, 30.0))), 0.0, 1.0)


def _calibrate_1d_oof(
    raw_probs: np.ndarray,
    y_train: np.ndarray,
    inner_splits: list[tuple[np.ndarray, np.ndarray]],
    method: str,
) -> np.ndarray:
    """Apply fast out-of-fold 1D Platt/isotonic/temperature calibration over raw OOF scores."""
    cal_oof = np.zeros_like(raw_probs, dtype=float)
    eps = 1e-6
    clipped = np.clip(raw_probs, eps, 1.0 - eps)

    for in_tr, in_va in inner_splits:
        y_in_tr = y_train[in_tr]
        if len(np.unique(y_in_tr)) < 2:
            cal_oof[in_va] = float(y_in_tr.mean())
            continue
        if method == "temperature":
            temp = fit_temperature_scaler(clipped[in_tr], y_in_tr, eps=eps)
            cal_oof[in_va] = apply_temperature_scaler(clipped[in_va], temp, eps=eps)
        elif method == "sigmoid":
            logits_tr = np.log(clipped[in_tr] / (1.0 - clipped[in_tr])).reshape(-1, 1)
            logits_va = np.log(clipped[in_va] / (1.0 - clipped[in_va])).reshape(-1, 1)
            lr = LogisticRegression(C=1.0, max_iter=200)
            lr.fit(logits_tr, y_in_tr)
            cal_oof[in_va] = lr.predict_proba(logits_va)[:, 1]
        else:
            iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
            iso.fit(clipped[in_tr], y_in_tr)
            cal_oof[in_va] = iso.predict(clipped[in_va])

    return np.clip(cal_oof, 0.0, 1.0)


def _predict_inner_oof_probs(
    base_estimator: BaseEstimator,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    groups_train: np.ndarray,
    calibration_method: str,
    n_inner_splits: int = 3,
) -> np.ndarray:
    """Generate leak-free inner OOF probabilities on training data for threshold tuning."""
    unique_groups = np.unique(groups_train)
    effective_splits = min(n_inner_splits, len(unique_groups))
    if effective_splits < 2:
        fitted = clone(base_estimator)
        fitted.fit(X_train, y_train)
        return np.asarray(fitted.predict_proba(X_train)[:, 1], dtype=float)

    inner_splits = list(GroupKFold(n_splits=effective_splits).split(X_train, y_train, groups_train))
    raw_oof = np.zeros(len(y_train), dtype=float)
    for in_tr, in_va in inner_splits:
        X_in_tr, y_in_tr = X_train.iloc[in_tr], y_train[in_tr]
        X_in_va = X_train.iloc[in_va]
        if len(np.unique(y_in_tr)) < 2:
            raw_oof[in_va] = float(y_in_tr.mean())
            continue
        est = clone(base_estimator)
        est.fit(X_in_tr, y_in_tr)
        raw_oof[in_va] = est.predict_proba(X_in_va)[:, 1]

    raw_oof = np.clip(raw_oof, 0.0, 1.0)
    if calibration_method == "none":
        return raw_oof
    return _calibrate_1d_oof(raw_oof, y_train, inner_splits, calibration_method)


def run_group_cv_benchmark(
    X: pd.DataFrame,
    y: pd.Series | np.ndarray,
    groups: pd.Series | np.ndarray,
    model_name: str,
    feature_set: str = "full",
    calibration_method: str = "none",
    class_weight: str | None = None,
    n_splits: int = 5,
    random_state: int = 42,
) -> ReliabilityExperimentResult:
    """Evaluate a test-reliability model with strict project-held-out GroupKFold splits.

    Guarantees:
    - Zero project overlap between train and test folds (checked explicitly per fold).
    - Calibrator and F1 threshold fitted exclusively inside training data.
    """
    if calibration_method not in ("none", "sigmoid", "isotonic", "temperature"):
        raise ValueError(
            f"Unsupported calibration_method '{calibration_method}'. Use 'none', 'sigmoid', 'isotonic', or 'temperature'."
        )

    y_arr = np.asarray(y, dtype=int)
    grp_arr = np.asarray(groups, dtype=str)
    unique_projects = np.unique(grp_arr)
    effective_splits = min(n_splits, len(unique_projects))
    if effective_splits < 2:
        raise ValueError("Need at least 2 distinct project groups for GroupKFold validation.")

    gkf = GroupKFold(n_splits=effective_splits)
    oof_probs = np.zeros(len(y_arr), dtype=float)
    oof_preds_tuned = np.zeros(len(y_arr), dtype=int)
    fold_records: list[dict[str, float | str]] = []

    for fold_idx, (tr_idx, te_idx) in enumerate(gkf.split(X, y_arr, grp_arr), start=1):
        tr_groups = set(grp_arr[tr_idx])
        te_groups = set(grp_arr[te_idx])
        assert tr_groups.isdisjoint(te_groups), "Group leakage detected between train and test folds!"

        X_tr, y_tr = X.iloc[tr_idx], y_arr[tr_idx]
        X_te, y_te = X.iloc[te_idx], y_arr[te_idx]
        grp_tr = grp_arr[tr_idx]

        base_est = build_reliability_estimator(
            model_name=model_name,
            random_state=random_state,
            class_weight=class_weight,
        )

        # 1. Select F1 threshold purely from inner OOF predictions on X_tr
        if model_name == "dummy_prior":
            fold_thr = 0.5
        else:
            inner_oof = _predict_inner_oof_probs(
                base_est, X_tr, y_tr, grp_tr, calibration_method=calibration_method
            )
            fold_thr = find_optimal_f1_threshold(y_tr, inner_oof)

        # 2. Fit final fold model (+ optional post-hoc calibrator using inner GroupKFold)
        if calibration_method == "temperature" and model_name != "dummy_prior":
            inner_cal_splits = list(
                GroupKFold(n_splits=min(3, len(np.unique(grp_tr)))).split(X_tr, y_tr, grp_tr)
            )
            inner_raw = np.zeros(len(y_tr), dtype=float)
            for in_tr, in_va in inner_cal_splits:
                y_in_tr = y_tr[in_tr]
                if len(np.unique(y_in_tr)) < 2:
                    inner_raw[in_va] = float(y_in_tr.mean())
                    continue
                in_est = clone(base_est)
                in_est.fit(X_tr.iloc[in_tr], y_in_tr)
                inner_raw[in_va] = in_est.predict_proba(X_tr.iloc[in_va])[:, 1]
            temp = fit_temperature_scaler(inner_raw, y_tr)
            fitted_model = clone(base_est)
            fitted_model.fit(X_tr, y_tr)
            raw_te = np.clip(np.asarray(fitted_model.predict_proba(X_te)[:, 1], dtype=float), 0.0, 1.0)
            probs_te = apply_temperature_scaler(raw_te, temp)
        elif calibration_method != "none" and model_name != "dummy_prior":
            inner_cal_splits = list(
                GroupKFold(n_splits=min(3, len(np.unique(grp_tr)))).split(X_tr, y_tr, grp_tr)
            )
            fitted_model = CalibratedClassifierCV(
                estimator=clone(base_est),
                method=calibration_method,
                cv=inner_cal_splits,
            )
            fitted_model.fit(X_tr, y_tr)
            probs_te = np.clip(np.asarray(fitted_model.predict_proba(X_te)[:, 1], dtype=float), 0.0, 1.0)
        else:
            fitted_model = clone(base_est)
            fitted_model.fit(X_tr, y_tr)
            probs_te = np.clip(np.asarray(fitted_model.predict_proba(X_te)[:, 1], dtype=float), 0.0, 1.0)

        oof_probs[te_idx] = probs_te
        oof_preds_tuned[te_idx] = (probs_te >= fold_thr).astype(int)

        fold_metrics = classification_and_calibration_metrics(y_te, probs_te, threshold=0.5)
        fold_records.append(
            {
                "fold": fold_idx,
                "n_test_samples": int(len(te_idx)),
                "n_test_flaky": int(y_te.sum()),
                "tuned_threshold": float(fold_thr),
                **fold_metrics,
            }
        )

    pooled_05 = classification_and_calibration_metrics(y_arr, oof_probs, threshold=0.5)

    pooled_tuned = dict(pooled_05)
    pooled_tuned["precision"] = float(precision_score(y_arr, oof_preds_tuned, zero_division=0))
    pooled_tuned["recall"] = float(recall_score(y_arr, oof_preds_tuned, zero_division=0))
    pooled_tuned["f1"] = float(f1_score(y_arr, oof_preds_tuned, zero_division=0))
    pooled_tuned["threshold"] = float(
        np.mean([float(r["tuned_threshold"]) for r in fold_records])
    )

    bins = tuple(compute_reliability_bins(y_arr, oof_probs, n_bins=10))
    return ReliabilityExperimentResult(
        model_name=model_name,
        calibration_method=calibration_method,
        feature_set=feature_set,
        n_samples=len(y_arr),
        n_projects=len(unique_projects),
        n_folds=effective_splits,
        pooled_metrics_at_05=pooled_05,
        pooled_metrics_at_oof_thr=pooled_tuned,
        fold_metrics_at_05=tuple(fold_records),
        reliability_bins=bins,
        oof_flaky_probs=oof_probs,
        oof_reliability_scores=1.0 - oof_probs,
        oof_true_labels=y_arr,
    )
