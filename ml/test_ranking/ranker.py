"""Reliability-aware, cost-sensitive test prioritisation strategies (`P(t, c)`).

Updated (`T-018`, `ISS-003`):
- Clearly distinguishes heuristic scoring formulas from `PointwiseTestRanker`
  (a pointwise binary fault-exposure classifier, NOT a pairwise/listwise LTR model
  such as LambdaMART; `LearnedTestRanker` is kept as a backward-compatible alias).
- Adds explicit `feature_columns` subsetting and `cost_mode` (`"none"`, `"raw"`,
  `"dampened"`) so static-only vs. coverage-enriched comparisons are strictly fair.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

STRATEGIES: tuple[str, ...] = (
    "random",
    "cost_only",
    "history_only",
    "relevance_only",
    "coverage_only",
    "hybrid_static_cov",
    "hybrid_static_cov_dampened",
    "hybrid_static_cov_q_dampened",
    "risk_relevance_cost",
    "reliability_relevance_cost",
    "conceptual_heuristic",
    "dampened_joint",
    "cost_unaware_joint",
    "weighted_power",
)


@dataclass(frozen=True)
class TestCandidate:
    """Feature bundle describing one candidate test t for a code change c."""

    __test__ = False

    test_name: str
    relevance_i: float
    risk_r: float
    reliability_q: float
    duration_d: float
    prior_fail_rate: float = 0.0
    coverage_score: float = 0.0


@dataclass(frozen=True)
class RankedTestDecision:
    """Prioritised test entry with priority score and contributing signal breakdown."""

    __test__ = False

    rank: int
    test_name: str
    priority_score: float
    strategy: str
    relevance_i: float
    risk_r: float
    reliability_q: float
    duration_d: float


def score_candidate(
    cand: TestCandidate,
    strategy: str,
    alpha: float = 1.0,
    beta: float = 1.0,
    gamma: float = 1.0,
    min_duration: float = 1e-3,
) -> float:
    """Compute numeric priority score for one test candidate under `strategy`.

    Documented transformations:
    - Raw cost divisor: `max(duration_d, min_duration)` (scales 1ms vs 1s by 1000x).
    - Dampened cost divisor: `1.0 + log1p(max(duration_d, min_duration))`.
    - Hybrid static+coverage relevance: `max(relevance_i, 0.85 * coverage_score)`.
    """
    d = max(float(cand.duration_d), min_duration)
    r = max(float(cand.risk_r), 0.0)
    i = max(float(cand.relevance_i), 0.0)
    q = max(float(cand.reliability_q), 0.0)
    cov = max(float(cand.coverage_score), 0.0)
    damp = 1.0 + float(np.log1p(d))
    hybrid = max(i, 0.85 * cov)

    if strategy == "cost_only":
        return 1.0 / d
    if strategy == "history_only":
        return float(cand.prior_fail_rate)
    if strategy == "relevance_only":
        return i
    if strategy == "coverage_only":
        return cov
    if strategy == "hybrid_static_cov":
        return hybrid
    if strategy == "hybrid_static_cov_dampened":
        return (r * hybrid) / damp
    if strategy == "hybrid_static_cov_q_dampened":
        return (r * hybrid * q) / damp
    if strategy == "risk_relevance_cost":
        # Ablation: omits test reliability Q(t) (tests H2)
        return (r * i) / d
    if strategy == "reliability_relevance_cost":
        # Ablation: omits change risk R(c) (tests H1)
        return (i * q) / d
    if strategy == "conceptual_heuristic":
        # Baseline formula: P(t, c) = [R(c) * I(t, c) * Q(t)] / D(t)
        return (r * i * q) / d
    if strategy == "dampened_joint":
        # Cost-dampened variant preventing sub-millisecond tests from dominating relevance
        return (r * i * q) / damp
    if strategy == "cost_unaware_joint":
        # Ablation: omits execution cost D(t)
        return r * i * q
    if strategy == "weighted_power":
        return ((r**alpha) * (i**beta) * (q**gamma)) / d
    raise ValueError(f"Unsupported ranking strategy '{strategy}'. Choose from {STRATEGIES}")


def rank_tests(
    candidates: list[TestCandidate],
    strategy: str = "conceptual_heuristic",
    seed: int = 42,
    alpha: float = 1.0,
    beta: float = 1.0,
    gamma: float = 1.0,
    min_duration: float = 1e-3,
) -> list[RankedTestDecision]:
    """Order candidate tests from highest priority to lowest under `strategy`."""
    if strategy not in STRATEGIES:
        raise ValueError(f"Unsupported ranking strategy '{strategy}'. Choose from {STRATEGIES}")
    if not candidates:
        return []

    if strategy == "random":
        rng = np.random.default_rng(seed)
        perm = rng.permutation(len(candidates))
        return [
            RankedTestDecision(
                rank=rank_idx,
                test_name=candidates[idx].test_name,
                priority_score=float(len(candidates) - rank_idx + 1),
                strategy=strategy,
                relevance_i=candidates[idx].relevance_i,
                risk_r=candidates[idx].risk_r,
                reliability_q=candidates[idx].reliability_q,
                duration_d=candidates[idx].duration_d,
            )
            for rank_idx, idx in enumerate(perm, start=1)
        ]

    scored = [
        (
            score_candidate(
                c,
                strategy=strategy,
                alpha=alpha,
                beta=beta,
                gamma=gamma,
                min_duration=min_duration,
            ),
            c,
        )
        for c in candidates
    ]
    # Deterministic tie-breaking: higher score first, then shorter duration, then name
    scored.sort(key=lambda item: (-item[0], item[1].duration_d, item[1].test_name))

    return [
        RankedTestDecision(
            rank=rank_idx,
            test_name=c.test_name,
            priority_score=float(sc),
            strategy=strategy,
            relevance_i=c.relevance_i,
            risk_r=c.risk_r,
            reliability_q=c.reliability_q,
            duration_d=c.duration_d,
        )
        for rank_idx, (sc, c) in enumerate(scored, start=1)
    ]


class PointwiseTestRanker:
    """Pointwise binary fault-exposure classifier used to rank `(test, commit)` candidates.

    Note (`ISS-003`): This is a pointwise probability model (`LogisticRegression` or
    `HistGradientBoostingClassifier`), NOT a pairwise/listwise learning-to-rank algorithm
    such as LambdaMART.
    """

    DEFAULT_FEATURE_COLUMNS: tuple[str, ...] = (
        "relevance_i",
        "risk_r",
        "reliability_q",
        "log_duration",
        "prior_fail_rate",
        "coverage_score",
        "risk_x_relevance",
        "joint_heuristic_score",
    )
    FEATURE_COLUMNS = DEFAULT_FEATURE_COLUMNS

    def __init__(
        self,
        model_type: str = "hist_gbdt",
        random_state: int = 42,
        feature_columns: tuple[str, ...] | None = None,
    ) -> None:
        self.model_type = model_type
        self.random_state = random_state
        selected = tuple(feature_columns) if feature_columns is not None else self.DEFAULT_FEATURE_COLUMNS
        invalid = set(selected) - set(self.DEFAULT_FEATURE_COLUMNS)
        if not selected or invalid:
            raise ValueError(f"Invalid feature_columns: {selected} (unknown: {sorted(invalid)})")
        self.feature_columns = selected

        self.estimator: BaseEstimator
        if model_type == "logistic_regression":
            self.estimator = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    ("clf", LogisticRegression(C=1.0, max_iter=1000, random_state=random_state)),
                ]
            )
        elif model_type == "hist_gbdt":
            self.estimator = HistGradientBoostingClassifier(
                max_iter=120,
                max_depth=4,
                learning_rate=0.05,
                random_state=random_state,
            )
        else:
            raise ValueError("model_type must be 'logistic_regression' or 'hist_gbdt'")

    def candidates_to_frame(self, candidates: list[TestCandidate]) -> pd.DataFrame:
        """Convert candidate objects into model feature matrix restricted to `self.feature_columns`."""
        rows = []
        for c in candidates:
            d = max(float(c.duration_d), 1e-3)
            all_feats = {
                "relevance_i": float(c.relevance_i),
                "risk_r": float(c.risk_r),
                "reliability_q": float(c.reliability_q),
                "log_duration": float(np.log1p(d)),
                "prior_fail_rate": float(c.prior_fail_rate),
                "coverage_score": float(c.coverage_score),
                "risk_x_relevance": float(c.risk_r * c.relevance_i),
                "joint_heuristic_score": float((c.risk_r * c.relevance_i * c.reliability_q) / d),
            }
            rows.append({col: all_feats[col] for col in self.feature_columns})
        return pd.DataFrame(rows, columns=list(self.feature_columns))

    def fit(self, candidates: list[TestCandidate], y_fault: np.ndarray | list[int]) -> "PointwiseTestRanker":
        """Fit binary fault-exposure classifier over historical `(test, commit)` pairs."""
        X = self.candidates_to_frame(candidates)
        y = np.asarray(y_fault, dtype=int)
        self.estimator.fit(X, y)
        return self

    def predict_proba(self, candidates: list[TestCandidate]) -> np.ndarray:
        """Predict pointwise fault probability in [0, 1] for each candidate."""
        if not candidates:
            return np.array([], dtype=float)
        X = self.candidates_to_frame(candidates)
        return np.clip(self.estimator.predict_proba(X)[:, 1], 0.0, 1.0)

    def rank(
        self,
        candidates: list[TestCandidate],
        cost_normalize: bool | None = None,
        cost_mode: str = "dampened",
        min_duration: float = 1e-3,
    ) -> list[RankedTestDecision]:
        """Rank candidate tests by predicted fault probability with explicit cost normalization.

        Args:
            candidates: Candidate tests to order.
            cost_normalize: Optional backward-compatible override (`True` -> `"raw"`, `False` -> `"none"`).
            cost_mode: `"none"` (`p`), `"raw"` (`p / d`), or `"dampened"` (`p / (1 + log1p(d))`).
        """
        if not candidates:
            return []
        eff_mode = cost_mode
        if cost_normalize is not None:
            eff_mode = "raw" if cost_normalize else "none"
        if eff_mode not in ("none", "raw", "dampened"):
            raise ValueError(f"Unsupported cost_mode '{eff_mode}'. Use 'none', 'raw', or 'dampened'.")

        probs = self.predict_proba(candidates)
        scored = []
        for p, c in zip(probs, candidates):
            d = max(float(c.duration_d), min_duration)
            if eff_mode == "none":
                score = float(p)
            elif eff_mode == "raw":
                score = float(p / d)
            else:
                score = float(p / (1.0 + float(np.log1p(d))))
            scored.append((score, c))

        scored.sort(key=lambda item: (-item[0], item[1].duration_d, item[1].test_name))
        return [
            RankedTestDecision(
                rank=rank_idx,
                test_name=c.test_name,
                priority_score=sc,
                strategy=f"pointwise_{self.model_type}_{eff_mode}",
                relevance_i=c.relevance_i,
                risk_r=c.risk_r,
                reliability_q=c.reliability_q,
                duration_d=c.duration_d,
            )
            for rank_idx, (sc, c) in enumerate(scored, start=1)
        ]


# Backward-compatible alias (clarified accurately as pointwise classifier)
LearnedTestRanker = PointwiseTestRanker
