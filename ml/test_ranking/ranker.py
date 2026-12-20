"""Reliability-aware, cost-sensitive test prioritisation strategies (`P(t, c)`)."""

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
    """Compute numeric priority score for one test candidate under `strategy`."""
    d = max(float(cand.duration_d), min_duration)
    r = max(float(cand.risk_r), 0.0)
    i = max(float(cand.relevance_i), 0.0)
    q = max(float(cand.reliability_q), 0.0)

    if strategy == "cost_only":
        return 1.0 / d
    if strategy == "history_only":
        return float(cand.prior_fail_rate)
    if strategy == "relevance_only":
        return i
    if strategy == "coverage_only":
        return float(cand.coverage_score)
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
        return (r * i * q) / (1.0 + float(np.log1p(d)))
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


class LearnedTestRanker:
    """Learned fault-probability ranker over candidate test-commit features."""

    FEATURE_COLUMNS: tuple[str, ...] = (
        "relevance_i",
        "risk_r",
        "reliability_q",
        "log_duration",
        "prior_fail_rate",
        "coverage_score",
        "risk_x_relevance",
        "joint_heuristic_score",
    )

    def __init__(self, model_type: str = "hist_gbdt", random_state: int = 42) -> None:
        self.model_type = model_type
        self.random_state = random_state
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

    @classmethod
    def candidates_to_frame(cls, candidates: list[TestCandidate]) -> pd.DataFrame:
        """Convert candidate objects into model feature matrix."""
        rows = []
        for c in candidates:
            d = max(float(c.duration_d), 1e-3)
            rows.append(
                {
                    "relevance_i": float(c.relevance_i),
                    "risk_r": float(c.risk_r),
                    "reliability_q": float(c.reliability_q),
                    "log_duration": float(np.log1p(d)),
                    "prior_fail_rate": float(c.prior_fail_rate),
                    "coverage_score": float(c.coverage_score),
                    "risk_x_relevance": float(c.risk_r * c.relevance_i),
                    "joint_heuristic_score": float((c.risk_r * c.relevance_i * c.reliability_q) / d),
                }
            )
        return pd.DataFrame(rows, columns=list(cls.FEATURE_COLUMNS))

    def fit(self, candidates: list[TestCandidate], y_fault: np.ndarray | list[int]) -> "LearnedTestRanker":
        """Fit binary fault-exposure model over historical `(test, commit)` pairs."""
        X = self.candidates_to_frame(candidates)
        y = np.asarray(y_fault, dtype=int)
        self.estimator.fit(X, y)
        return self

    def rank(
        self,
        candidates: list[TestCandidate],
        cost_normalize: bool = True,
        min_duration: float = 1e-3,
    ) -> list[RankedTestDecision]:
        """Rank candidate tests by predicted fault probability (optionally divided by duration)."""
        if not candidates:
            return []
        X = self.candidates_to_frame(candidates)
        probs = np.clip(self.estimator.predict_proba(X)[:, 1], 0.0, 1.0)
        scored = []
        for p, c in zip(probs, candidates):
            score = float(p / max(float(c.duration_d), min_duration)) if cost_normalize else float(p)
            scored.append((score, c))
        scored.sort(key=lambda item: (-item[0], item[1].duration_d, item[1].test_name))
        return [
            RankedTestDecision(
                rank=rank_idx,
                test_name=c.test_name,
                priority_score=sc,
                strategy=f"learned_{self.model_type}",
                relevance_i=c.relevance_i,
                risk_r=c.risk_r,
                reliability_q=c.reliability_q,
                duration_d=c.duration_d,
            )
            for rank_idx, (sc, c) in enumerate(scored, start=1)
        ]

