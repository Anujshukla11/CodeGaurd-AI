"""Unit tests for ml.test_reliability.pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.test_reliability.pipeline import (
    ReliabilityModelBundle,
    build_reliability_estimator,
    run_group_cv_benchmark,
)


def _make_grouped_synthetic_data(n_projects: int = 5, per_project: int = 30):
    rng = np.random.default_rng(42)
    frames = []
    labels = []
    groups = []
    for p_idx in range(n_projects):
        f1 = rng.normal(0, 1, per_project)
        f2 = rng.uniform(0, 10, per_project)
        # Introduce NaNs to test pipeline imputation
        f2[0] = np.nan
        logits = 1.5 * f1 + 0.2 * np.nan_to_num(f2, nan=5.0) - 2.0
        probs = 1.0 / (1.0 + np.exp(-logits))
        y = (rng.uniform(0, 1, per_project) < probs).astype(int)
        # Ensure both classes appear in every synthetic project
        y[0], y[1] = 0, 1
        frames.append(pd.DataFrame({"f1": f1, "f2": f2}))
        labels.append(y)
        groups.extend([f"proj_{p_idx}"] * per_project)

    X = pd.concat(frames, ignore_index=True)
    y_all = pd.Series(np.concatenate(labels))
    grp_all = pd.Series(groups)
    return X, y_all, grp_all


def test_group_cv_benchmark_supports_calibration_and_nan_imputation() -> None:
    X, y, groups = _make_grouped_synthetic_data()

    for cal in ("none", "sigmoid", "isotonic"):
        res = run_group_cv_benchmark(
            X=X,
            y=y,
            groups=groups,
            model_name="logistic_regression",
            feature_set="synthetic",
            calibration_method=cal,
            n_splits=5,
            random_state=42,
        )
        assert res.n_samples == len(X)
        assert res.n_projects == 5
        assert res.n_folds == 5
        assert np.all((res.oof_flaky_probs >= 0.0) & (res.oof_flaky_probs <= 1.0))
        assert np.allclose(res.oof_reliability_scores, 1.0 - res.oof_flaky_probs)
        assert 0.0 <= res.pooled_metrics_at_05["ece"] <= 1.0
        assert 0.0 <= res.pooled_metrics_at_05["pr_auc"] <= 1.0


def test_reliability_model_bundle_outputs_q_t() -> None:
    X, y, _ = _make_grouped_synthetic_data(n_projects=2, per_project=20)
    est = build_reliability_estimator("random_forest", random_state=42)
    est.fit(X, y)
    bundle = ReliabilityModelBundle(estimator=est, feature_columns=("f1", "f2"))
    p_flaky = bundle.predict_flaky_proba(X)
    q_rel = bundle.predict_reliability(X)
    assert np.all((p_flaky >= 0.0) & (p_flaky <= 1.0))
    assert np.allclose(q_rel, 1.0 - p_flaky)


def test_group_cv_validation_errors() -> None:
    X = pd.DataFrame({"f1": [1.0, 2.0]})
    y = pd.Series([0, 1])
    groups = pd.Series(["only_one_proj", "only_one_proj"])
    with pytest.raises(ValueError):
        run_group_cv_benchmark(X, y, groups, model_name="logistic_regression")
    with pytest.raises(ValueError):
        run_group_cv_benchmark(X, y, pd.Series(["p1", "p2"]), model_name="unknown_model")

