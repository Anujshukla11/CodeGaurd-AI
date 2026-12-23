"""Unit tests for sequential Beta-Binomial Q(t), Welford runtime stats, and temperature scaling."""

from __future__ import annotations

import numpy as np
import pytest

from ml.common.metrics import (
    adaptive_expected_calibration_error,
    brier_skill_score,
    safe_log_loss,
)
from ml.test_reliability.pipeline import (
    apply_temperature_scaler,
    fit_temperature_scaler,
    run_group_cv_benchmark,
)
from ml.test_reliability.sequential import SequentialReliabilityEstimator
from ml.tests.test_reliability_pipeline import _make_grouped_synthetic_data


def test_cold_start_uncertainty_shrinks_and_rerun_pair_spares_deterministic_failures() -> None:
    est = SequentialReliabilityEstimator(prior_flaky_prob=0.05, prior_strength_kappa=20.0)
    cold = est.estimate()
    assert cold.evidence_tier == "cold_start"
    assert cold.runtime_mean is None
    assert cold.runtime_std is None
    assert cold.q_ci_low < cold.q_reliability_mean < cold.q_ci_high

    # Consistent Fail -> Fail (deterministic regression) must NOT reduce Q(t)!
    for _ in range(5):
        est.update_rerun_pair(first_failed=True, rerun_failed=True, duration_seconds=0.2)
    after_det = est.estimate()
    assert after_det.n_deterministic_fail_events == 5
    assert after_det.n_flaky_events == 0
    assert after_det.q_reliability_mean == cold.q_reliability_mean
    assert after_det.runtime_mean == pytest.approx(0.2, abs=1e-6)
    assert after_det.runtime_std == pytest.approx(0.0, abs=1e-6)

    # Flip (Fail -> Pass) erodes Q(t), while 60 stable passes shrink uncertainty width
    est.update_rerun_pair(first_failed=True, rerun_failed=False, duration_seconds=0.5)
    after_flip = est.estimate()
    assert after_flip.n_flaky_events == 1
    assert after_flip.q_reliability_mean < cold.q_reliability_mean
    assert after_flip.runtime_std is not None and after_flip.runtime_std > 0.0

    est.update_batch_counts(n_stable=60, n_flaky=0)
    estab = est.estimate()
    assert estab.evidence_tier == "established"
    assert estab.uncertainty_width < cold.uncertainty_width

    with pytest.raises(ValueError):
        SequentialReliabilityEstimator(prior_flaky_prob=1.5)
    with pytest.raises(ValueError):
        SequentialReliabilityEstimator(prior_strength_kappa=0.0)


def test_adaptive_ece_bss_log_loss_and_temperature_scaling() -> None:
    # Skewed tail: 90 non-flaky predictions all in [0.00, 0.09] with wrong mean 0.08 vs true 0.0
    y = np.array([0] * 90 + [1] * 10)
    p_bad = np.array([0.08] * 90 + [0.90] * 10)
    assert adaptive_expected_calibration_error(y, p_bad, n_bins=10) > 0.05
    assert brier_skill_score(y, y.astype(float), ref_prob=0.1) == pytest.approx(1.0)
    assert safe_log_loss(np.array([0, 0, 0]), np.array([0.1, 0.2, 0.1])) > 0.0

    # Temperature scaling preserves strict ranking while softening overconfident logits
    rng = np.random.default_rng(7)
    y_syn = rng.integers(0, 2, size=200)
    raw = np.clip(0.05 + 0.90 * y_syn + rng.normal(0, 0.3, size=200), 0.001, 0.999)
    overconf = np.where(raw > 0.5, 0.99, 0.01)
    t_fit = fit_temperature_scaler(overconf, y_syn)
    soft = apply_temperature_scaler(overconf, t_fit)
    assert t_fit > 1.0
    assert np.all((soft >= 0.0) & (soft <= 1.0))
    assert safe_log_loss(y_syn, soft) < safe_log_loss(y_syn, overconf)

    # Full GroupKFold integration check for `calibration_method="temperature"`
    X, y_g, grp = _make_grouped_synthetic_data()
    res = run_group_cv_benchmark(
        X=X, y=y_g, groups=grp, model_name="logistic_regression", calibration_method="temperature"
    )
    assert "adaptive_ece" in res.pooled_metrics_at_05
    assert "log_loss" in res.pooled_metrics_at_05
    assert np.all((res.oof_flaky_probs >= 0.0) & (res.oof_flaky_probs <= 1.0))


def test_betaincinv_exact_equivalence_and_clone_isolation() -> None:
    import math
    from scipy.special import betaincinv
    from scipy.stats import beta as beta_dist

    probs = [-0.1, 0.0, 1e-12, 0.025, 0.05, 0.5, 0.95, 0.975, 1.0 - 1e-12, 1.0, 1.1, float("nan")]
    params = [
        (1e-3, 1e-3), (1e-3, 100.0), (100.0, 1e-3), (0.1825, 4.8175),
        (1.0, 1.0), (500.0, 50.0), (1e6, 1e2), (0.0, 1.0), (1.0, 0.0),
        (-1.0, 2.0), (float("nan"), 1.0), (float("inf"), 1.0),
    ]
    for a, b in params:
        for q in probs:
            ref = float(beta_dist.ppf(q, a, b))
            got = float(betaincinv(a, b, q))
            if math.isnan(ref):
                assert math.isnan(got)
            else:
                assert got == ref

    # Array equivalence
    arr_a = np.array([1.0, 10.0, 50.0])
    arr_b = np.array([1.0, 2.0, 5.0])
    arr_q = np.array([0.05, 0.5, 0.95])
    np.testing.assert_array_equal(betaincinv(arr_a, arr_b, arr_q), beta_dist.ppf(arr_q, arr_a, arr_b))

    # Clone isolation: mutating clone MUST NOT affect original or vice versa
    orig = SequentialReliabilityEstimator(prior_flaky_prob=0.05, prior_strength_kappa=5.0, decay=0.95)
    orig.update_flaky_observation(False)
    orig.update_flaky_observation(True)
    orig.update_duration(0.25)
    snap_before = orig.estimate()
    key_before = orig.posterior_key()

    cloned = orig.clone()
    cloned.update_flaky_observation(True)
    cloned.update_rerun_pair(True, True, duration_seconds=9.9)
    assert orig.estimate() == snap_before
    assert orig.posterior_key() == key_before
    assert cloned.posterior_key() != key_before
    assert cloned.estimate().n_deterministic_fail_events == 1
    assert orig.estimate().n_deterministic_fail_events == 0

