"""Chronological and cross-project training/evaluation pipelines for Change-Risk R(c)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold, PredefinedSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.common.metrics import classification_and_calibration_metrics


@dataclass(frozen=True)
class ChangeRiskResult:
    """Evaluation output for a change-risk prediction experiment."""

    model_name: str
    split_strategy: str
    calibration_method: str
    n_train: int
    n_test: int
    metrics: dict[str, float]
    test_probabilities: np.ndarray
    test_labels: np.ndarray


def precision_recall_at_k_fraction(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    top_fraction: float,
) -> tuple[float, float]:
    """Compute Precision@K and Recall@K for the top `top_fraction` highest-risk commits."""
    y_t = np.asarray(y_true, dtype=int)
    y_p = np.asarray(y_prob, dtype=float)
    n = len(y_t)
    if n == 0 or not (0.0 < top_fraction <= 1.0):
        return 0.0, 0.0
    k = max(1, int(np.ceil(n * top_fraction)))
    order = np.argsort(-y_p, kind="mergesort")[:k]
    hits = int(y_t[order].sum())
    total_pos = int(y_t.sum())
    precision_k = hits / k
    recall_k = (hits / total_pos) if total_pos > 0 else 0.0
    return float(precision_k), float(recall_k)


def build_risk_estimator(
    model_name: str,
    random_state: int = 42,
    class_weight: str | None = None,
) -> BaseEstimator:
    """Construct a scikit-learn pipeline for tabular commit change-risk prediction."""
    imputer = SimpleImputer(strategy="median", add_indicator=True)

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
                        max_depth=8,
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
                        max_depth=5,
                        learning_rate=0.05,
                        min_samples_leaf=10,
                        class_weight=class_weight,
                        random_state=random_state,
                    ),
                ),
            ]
        )

    raise ValueError(
        f"Unsupported risk model_name '{model_name}'. "
        "Use churn_heuristic, logistic_regression, random_forest, or hist_gbdt."
    )


def _rank_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> dict[str, float]:
    base = classification_and_calibration_metrics(y_true, y_prob, threshold=0.5)
    p10, r10 = precision_recall_at_k_fraction(y_true, y_prob, 0.10)
    p20, r20 = precision_recall_at_k_fraction(y_true, y_prob, 0.20)
    base.update(
        {
            "precision_at_10pct": p10,
            "recall_at_10pct": r10,
            "precision_at_20pct": p20,
            "recall_at_20pct": r20,
        }
    )
    return base


def evaluate_chronological_split(
    X: pd.DataFrame,
    y: pd.Series | np.ndarray,
    timestamps: pd.Series | np.ndarray,
    model_name: str = "logistic_regression",
    train_fraction: float = 0.70,
    calibration_method: str = "none",
    class_weight: str | None = None,
    random_state: int = 42,
) -> ChangeRiskResult:
    """Train on earlier commits and evaluate strictly on future commits (`max_tr < min_te`)."""
    if calibration_method not in ("none", "sigmoid", "isotonic"):
        raise ValueError(f"Unsupported calibration_method: {calibration_method}")

    ts_arr = np.asarray(timestamps, dtype=int)
    y_arr = np.asarray(y, dtype=int)
    order = np.argsort(ts_arr, kind="mergesort")
    X_sorted = X.iloc[order].reset_index(drop=True)
    y_sorted = y_arr[order]
    ts_sorted = ts_arr[order]

    split_idx = int(len(X_sorted) * train_fraction)
    # Advance split index across any timestamp ties so max(train_ts) < min(test_ts) holds strictly
    while 0 < split_idx < len(ts_sorted) and ts_sorted[split_idx - 1] == ts_sorted[split_idx]:
        split_idx += 1

    if split_idx <= 0 or split_idx >= len(X_sorted):
        raise ValueError("Cannot construct non-empty chronological train/test split with distinct timestamps.")

    assert int(ts_sorted[split_idx - 1]) < int(ts_sorted[split_idx]), "Temporal leakage detected!"

    X_tr, y_tr = X_sorted.iloc[:split_idx], y_sorted[:split_idx]
    X_te, y_te = X_sorted.iloc[split_idx:], y_sorted[split_idx:]

    if model_name == "churn_heuristic":
        if "total_churn" not in X_tr.columns:
            raise ValueError("churn_heuristic requires 'total_churn' column in X.")
        max_tr_churn = max(float(X_tr["total_churn"].max()), 1.0)
        probs = np.clip(X_te["total_churn"].to_numpy(dtype=float) / max_tr_churn, 0.0, 1.0)
    else:
        est = build_risk_estimator(model_name, random_state=random_state, class_weight=class_weight)
        if len(np.unique(y_tr)) < 2:
            probs = np.full(len(X_te), float(y_tr.mean()), dtype=float)
        elif calibration_method != "none" and len(X_tr) >= 20:
            # Temporal pre-fit calibration on tail 20% of training window
            cal_split = int(len(X_tr) * 0.80)
            while 0 < cal_split < len(X_tr) and ts_sorted[cal_split - 1] == ts_sorted[cal_split]:
                cal_split += 1
            if 0 < cal_split < len(X_tr) and len(np.unique(y_tr[:cal_split])) == 2 and len(np.unique(y_tr[cal_split:])) == 2:
                test_fold = np.concatenate([np.full(cal_split, -1), np.zeros(len(X_tr) - cal_split, dtype=int)])
                cal = CalibratedClassifierCV(
                    estimator=clone(est),
                    method=calibration_method,
                    cv=PredefinedSplit(test_fold),
                )
                cal.fit(X_tr, y_tr)
                probs = np.clip(cal.predict_proba(X_te)[:, 1], 0.0, 1.0)
            else:
                est.fit(X_tr, y_tr)
                probs = np.clip(est.predict_proba(X_te)[:, 1], 0.0, 1.0)
        else:
            est.fit(X_tr, y_tr)
            probs = np.clip(est.predict_proba(X_te)[:, 1], 0.0, 1.0)

    return ChangeRiskResult(
        model_name=model_name,
        split_strategy="chronological",
        calibration_method=calibration_method,
        n_train=len(X_tr),
        n_test=len(X_te),
        metrics=_rank_metrics(y_te, probs),
        test_probabilities=probs,
        test_labels=y_te,
    )


def evaluate_cross_project_risk(
    X: pd.DataFrame,
    y: pd.Series | np.ndarray,
    groups: pd.Series | np.ndarray,
    model_name: str = "logistic_regression",
    calibration_method: str = "none",
    class_weight: str | None = None,
    n_splits: int = 5,
    random_state: int = 42,
) -> ChangeRiskResult:
    """Evaluate change-risk model across unseen projects using GroupKFold."""
    y_arr = np.asarray(y, dtype=int)
    grp_arr = np.asarray(groups, dtype=str)
    unique_projects = np.unique(grp_arr)
    eff_splits = min(n_splits, len(unique_projects))
    if eff_splits < 2:
        raise ValueError("Need at least 2 distinct projects for cross-project GroupKFold evaluation.")

    gkf = GroupKFold(n_splits=eff_splits)
    oof_probs = np.zeros(len(y_arr), dtype=float)
    fold_metrics: list[dict[str, float]] = []

    for tr_idx, te_idx in gkf.split(X, y_arr, grp_arr):
        assert set(grp_arr[tr_idx]).isdisjoint(set(grp_arr[te_idx]))
        X_tr, y_tr = X.iloc[tr_idx], y_arr[tr_idx]
        X_te, y_te = X.iloc[te_idx], y_arr[te_idx]

        if model_name == "churn_heuristic":
            max_tr_churn = max(float(X_tr["total_churn"].max()), 1.0)
            probs = np.clip(X_te["total_churn"].to_numpy(dtype=float) / max_tr_churn, 0.0, 1.0)
        elif len(np.unique(y_tr)) < 2:
            probs = np.full(len(X_te), float(y_tr.mean()), dtype=float)
        else:
            est = build_risk_estimator(model_name, random_state=random_state, class_weight=class_weight)
            if calibration_method != "none":
                cal_splits = list(
                    GroupKFold(n_splits=min(3, len(np.unique(grp_arr[tr_idx])))).split(
                        X_tr, y_tr, grp_arr[tr_idx]
                    )
                )
                model = CalibratedClassifierCV(estimator=clone(est), method=calibration_method, cv=cal_splits)
                model.fit(X_tr, y_tr)
            else:
                model = clone(est)
                model.fit(X_tr, y_tr)
            probs = np.clip(model.predict_proba(X_te)[:, 1], 0.0, 1.0)

        oof_probs[te_idx] = probs
        fold_metrics.append(_rank_metrics(y_te, probs))

    # Store mean across folds alongside pooled metrics
    pooled = _rank_metrics(y_arr, oof_probs)
    for key in ("pr_auc", "roc_auc", "brier_score", "ece", "precision_at_10pct", "recall_at_10pct"):
        vals = [fm[key] for fm in fold_metrics if not np.isnan(fm[key])]
        pooled[f"fold_mean_{key}"] = float(np.mean(vals)) if vals else float("nan")

    return ChangeRiskResult(
        model_name=model_name,
        split_strategy="cross_project_group_kfold",
        calibration_method=calibration_method,
        n_train=len(y_arr),
        n_test=len(y_arr),
        metrics=pooled,
        test_probabilities=oof_probs,
        test_labels=y_arr,
    )


def evaluate_per_project_chronological(
    X: pd.DataFrame,
    y: pd.Series | np.ndarray,
    timestamps: pd.Series | np.ndarray,
    groups: pd.Series | np.ndarray,
    model_name: str = "logistic_regression",
    train_fraction: float = 0.70,
    calibration_method: str = "none",
    class_weight: str | None = None,
    random_state: int = 42,
) -> dict[str, ChangeRiskResult]:
    """Run strict chronological evaluation independently inside each project."""
    grp_arr = np.asarray(groups, dtype=str)
    y_arr = np.asarray(y, dtype=int)
    ts_arr = np.asarray(timestamps, dtype=int)

    results: dict[str, ChangeRiskResult] = {}
    for pid in sorted(np.unique(grp_arr).tolist()):
        mask = grp_arr == pid
        if mask.sum() < 10:
            continue
        sub_X = X.iloc[mask].reset_index(drop=True)
        sub_y = y_arr[mask]
        sub_ts = ts_arr[mask]
        if len(np.unique(sub_ts)) < 2:
            continue
        try:
            res = evaluate_chronological_split(
                X=sub_X,
                y=sub_y,
                timestamps=sub_ts,
                model_name=model_name,
                train_fraction=train_fraction,
                calibration_method=calibration_method,
                class_weight=class_weight,
                random_state=random_state,
            )
            metrics_with_counts = dict(res.metrics)
            metrics_with_counts["n_test_positives"] = float(res.test_labels.sum())
            metrics_with_counts["low_power"] = 1.0 if int(res.test_labels.sum()) < 5 else 0.0
            results[pid] = ChangeRiskResult(
                model_name=res.model_name,
                split_strategy="per_project_chronological",
                calibration_method=res.calibration_method,
                n_train=res.n_train,
                n_test=res.n_test,
                metrics=metrics_with_counts,
                test_probabilities=res.test_probabilities,
                test_labels=res.test_labels,
            )
        except ValueError:
            continue
    return results


def bootstrap_pr_auc_delta_ci(
    y_true: np.ndarray,
    probs_model: np.ndarray,
    probs_baseline: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Paired bootstrap 95% CI for `PR-AUC(model) - PR-AUC(baseline)`."""
    from sklearn.metrics import average_precision_score

    y_t = np.asarray(y_true, dtype=int)
    p_m = np.asarray(probs_model, dtype=float)
    p_b = np.asarray(probs_baseline, dtype=float)
    if len(np.unique(y_t)) < 2:
        return {"delta": float("nan"), "ci_low": float("nan"), "ci_high": float("nan"), "n_valid_boot": 0.0}

    obs_delta = float(average_precision_score(y_t, p_m) - average_precision_score(y_t, p_b))
    rng = np.random.default_rng(seed)
    n = len(y_t)
    deltas: list[float] = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb = y_t[idx]
        if len(np.unique(yb)) < 2:
            continue
        deltas.append(float(average_precision_score(yb, p_m[idx]) - average_precision_score(yb, p_b[idx])))
    if not deltas:
        return {"delta": obs_delta, "ci_low": float("nan"), "ci_high": float("nan"), "n_valid_boot": 0.0}
    lo, hi = np.quantile(deltas, [0.025, 0.975])
    return {
        "delta": obs_delta,
        "ci_low": float(lo),
        "ci_high": float(hi),
        "n_valid_boot": float(len(deltas)),
    }
