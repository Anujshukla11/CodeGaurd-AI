"""Cold-start prior + sequential Beta-Binomial test-reliability updater (`T-019`).

Supports two regimes cleanly:
1. Cold-start (`n_obs == 0`): derives Beta prior `Beta(alpha_0, beta_0)` from a calibrated
   unseen-project flakiness probability `p_flaky_prior` and effective prior strength `kappa`.
   Wait: when a test has limited history (`n_obs < 10`), `uncertainty_width` stays wide
   and `evidence_tier` explicitly reports `"cold_start"` or `"low_history"` so downstream
   tools never treat an unseen test as proven reliable.
2. Live CI sequential updates:
   - `update_rerun_pair(first_failed, rerun_passed)`: records confirmed flip evidence
     (`first_failed and rerun_passed`, or `not first_failed and not rerun_passed`) without
     blindly marking deterministic regression failures as flaky.
   - `update_flaky_observation(is_flaky_event)`: updates Beta posterior directly with
     optional exponential recency decay `decay ∈ (0, 1]`.
   - `update_duration(duration_seconds)`: Welford online mean/variance/CV tracker
     (returns `None` for variance/std/CV until `>= 2` executions exist — no fake zeros!).
"""

from __future__ import annotations

from dataclasses import dataclass
import math

from scipy.special import betaincinv


@dataclass(frozen=True)
class ReliabilityEstimate:
    """Posterior test-reliability estimate `Q(t) = 1 - P(flaky)` with uncertainty."""

    p_flaky_mean: float
    q_reliability_mean: float
    q_ci_low: float
    q_ci_high: float
    ci_level: float
    uncertainty_width: float
    alpha_stable: float
    beta_flaky: float
    n_observations: int
    n_flaky_events: int
    n_deterministic_fail_events: int
    evidence_tier: str  # "cold_start", "low_history", "moderate_history", "established"
    runtime_count: int
    runtime_mean: float | None
    runtime_std: float | None
    runtime_cv: float | None


def _evidence_tier(n_obs: int) -> str:
    if n_obs <= 0:
        return "cold_start"
    if n_obs < 10:
        return "low_history"
    if n_obs < 50:
        return "moderate_history"
    return "established"


class SequentialReliabilityEstimator:
    """Conjugate Beta-Binomial updater for `Q(t)` plus Welford online runtime stats."""

    def __init__(
        self,
        prior_flaky_prob: float = 0.0365,
        prior_strength_kappa: float = 20.0,
        decay: float = 1.0,
        ci_level: float = 0.90,
        eps: float = 1e-4,
    ) -> None:
        if not (0.0 <= prior_flaky_prob <= 1.0):
            raise ValueError(f"prior_flaky_prob must be in [0, 1], got {prior_flaky_prob}")
        if prior_strength_kappa <= 0.0:
            raise ValueError(f"prior_strength_kappa must be > 0, got {prior_strength_kappa}")
        if not (0.0 < decay <= 1.0):
            raise ValueError(f"decay must be in (0, 1], got {decay}")
        if not (0.0 < ci_level < 1.0):
            raise ValueError(f"ci_level must be in (0, 1), got {ci_level}")

        p0 = min(max(float(prior_flaky_prob), eps), 1.0 - eps)
        self._prior_p = p0
        self._kappa = float(prior_strength_kappa)
        self._decay = float(decay)
        self._ci_level = float(ci_level)

        # `alpha` counts stable/non-flaky evidence; `beta` counts flaky evidence
        self._alpha = self._kappa * (1.0 - p0)
        self._beta = self._kappa * p0
        self._n_obs = 0
        self._n_flaky = 0
        self._n_det_fail = 0

        # Welford online runtime tracker
        self._rt_count = 0
        self._rt_mean = 0.0
        self._rt_m2 = 0.0

    @classmethod
    def uninformative(cls, decay: float = 1.0, ci_level: float = 0.90) -> "SequentialReliabilityEstimator":
        """Create a flat `Beta(1, 1)` uniform baseline updater."""
        return cls(prior_flaky_prob=0.5, prior_strength_kappa=2.0, decay=decay, ci_level=ci_level)

    def _apply_decay(self) -> None:
        if self._decay < 1.0:
            # Decay only accumulated counts while never decaying below a tiny positive floor
            self._alpha = max(1e-3, self._alpha * self._decay)
            self._beta = max(1e-3, self._beta * self._decay)

    def update_flaky_observation(self, is_flaky_event: bool) -> None:
        """Update posterior with one binary flaky/stable observation."""
        self._apply_decay()
        self._n_obs += 1
        if is_flaky_event:
            self._beta += 1.0
            self._n_flaky += 1
        else:
            self._alpha += 1.0

    def update_batch_counts(self, n_stable: int, n_flaky: int) -> None:
        """Fast conjugate update from batch `(n_stable, n_flaky)` counts (exact when `decay == 1.0`)."""
        if n_stable < 0 or n_flaky < 0:
            raise ValueError("Observation counts must be non-negative.")
        if self._decay < 1.0:
            for _ in range(n_stable):
                self.update_flaky_observation(False)
            for _ in range(n_flaky):
                self.update_flaky_observation(True)
            return
        self._alpha += float(n_stable)
        self._beta += float(n_flaky)
        self._n_obs += int(n_stable + n_flaky)
        self._n_flaky += int(n_flaky)

    def update_rerun_pair(
        self,
        first_failed: bool,
        rerun_failed: bool,
        duration_seconds: float | None = None,
    ) -> None:
        """Update reliability from a same-commit test + rerun pair.

        - Pass -> Pass: stable observation.
        - Pass <-> Fail (outcome flip on identical code): flaky evidence!
        - Fail -> Fail: consistent failure (tracked as `n_deterministic_fail_events`,
          NOT counted as flaky evidence so genuine regressions never erode `Q(t)`!).
        """
        if duration_seconds is not None:
            self.update_duration(duration_seconds)
        if first_failed != rerun_failed:
            self.update_flaky_observation(True)
        elif not first_failed and not rerun_failed:
            self.update_flaky_observation(False)
        else:
            # Consistent failure on both runs -> likely deterministic regression/error, not flakiness
            self._n_det_fail += 1

    def update_duration(self, duration_seconds: float) -> None:
        """Record one non-negative test execution duration using Welford's online algorithm."""
        val = max(0.0, float(duration_seconds))
        self._rt_count += 1
        delta = val - self._rt_mean
        self._rt_mean += delta / self._rt_count
        delta2 = val - self._rt_mean
        self._rt_m2 += delta * delta2

    def clone(self) -> "SequentialReliabilityEstimator":
        """Return an independent copy with identical scalar state (zero mutable sharing)."""
        copy_obj = object.__new__(self.__class__)
        copy_obj._prior_p = self._prior_p
        copy_obj._kappa = self._kappa
        copy_obj._decay = self._decay
        copy_obj._ci_level = self._ci_level
        copy_obj._alpha = self._alpha
        copy_obj._beta = self._beta
        copy_obj._n_obs = self._n_obs
        copy_obj._n_flaky = self._n_flaky
        copy_obj._n_det_fail = self._n_det_fail
        copy_obj._rt_count = self._rt_count
        copy_obj._rt_mean = self._rt_mean
        copy_obj._rt_m2 = self._rt_m2
        return copy_obj

    def posterior_key(self) -> tuple[float, float, float, int, int, int]:
        """Return immutable identity of all fields affecting Beta posterior bounds & tier."""
        return (
            self._alpha,
            self._beta,
            self._ci_level,
            self._n_obs,
            self._n_flaky,
            self._n_det_fail,
        )

    def estimate(self) -> ReliabilityEstimate:
        """Return posterior mean `Q(t)`, exact credible interval, evidence tier, and runtime stats."""
        total = self._alpha + self._beta
        q_mean = self._alpha / total
        p_flaky = 1.0 - q_mean
        tail = 0.5 * (1.0 - self._ci_level)
        # Equivalent to `scipy.stats.beta.ppf` without scalar Python dispatch overhead
        q_lo = float(betaincinv(self._alpha, self._beta, tail))
        q_hi = float(betaincinv(self._alpha, self._beta, 1.0 - tail))

        if self._rt_count == 0:
            rt_mean = None
            rt_std = None
            rt_cv = None
        elif self._rt_count == 1:
            rt_mean = round(self._rt_mean, 6)
            rt_std = None
            rt_cv = None
        else:
            var = max(0.0, self._rt_m2 / (self._rt_count - 1))
            std = math.sqrt(var)
            rt_mean = round(self._rt_mean, 6)
            rt_std = round(std, 6)
            rt_cv = round(std / self._rt_mean, 6) if self._rt_mean > 1e-12 else None

        return ReliabilityEstimate(
            p_flaky_mean=float(p_flaky),
            q_reliability_mean=float(q_mean),
            q_ci_low=q_lo,
            q_ci_high=q_hi,
            ci_level=self._ci_level,
            uncertainty_width=float(q_hi - q_lo),
            alpha_stable=float(self._alpha),
            beta_flaky=float(self._beta),
            n_observations=self._n_obs,
            n_flaky_events=self._n_flaky,
            n_deterministic_fail_events=self._n_det_fail,
            evidence_tier=_evidence_tier(self._n_obs),
            runtime_count=self._rt_count,
            runtime_mean=rt_mean,
            runtime_std=rt_std,
            runtime_cv=rt_cv,
        )

