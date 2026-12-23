"""Unit tests for ml.test_ranking heuristics, ablations, and learned ranker."""

from __future__ import annotations

import pytest

from ml.test_ranking import STRATEGIES, LearnedTestRanker, TestCandidate, rank_tests


def test_conceptual_heuristic_balances_risk_relevance_reliability_and_cost() -> None:
    candidates = [
        TestCandidate("t_flaky_slow", relevance_i=0.9, risk_r=0.8, reliability_q=0.2, duration_d=2.0, prior_fail_rate=0.5, coverage_score=0.9),
        TestCandidate("t_rel_fast", relevance_i=0.9, risk_r=0.8, reliability_q=0.98, duration_d=0.5, prior_fail_rate=0.1, coverage_score=0.6),
        TestCandidate("t_irrelevant", relevance_i=0.0, risk_r=0.8, reliability_q=1.0, duration_d=0.1, prior_fail_rate=0.0, coverage_score=0.1),
    ]

    ranked = rank_tests(candidates, strategy="conceptual_heuristic")
    assert [r.test_name for r in ranked] == ["t_rel_fast", "t_flaky_slow", "t_irrelevant"]

    # Coverage-only picks t_flaky_slow first (highest coverage_score)
    cov_ranked = rank_tests(candidates, strategy="coverage_only")
    assert cov_ranked[0].test_name == "t_flaky_slow"

    # Cost-only picks t_irrelevant first (shortest duration)
    cost_ranked = rank_tests(candidates, strategy="cost_only")
    assert cost_ranked[0].test_name == "t_irrelevant"

    # Every documented strategy produces a complete valid ranking
    for strat in STRATEGIES:
        out = rank_tests(candidates, strategy=strat, seed=42)
        assert len(out) == 3

    with pytest.raises(ValueError):
        rank_tests(candidates, strategy="nonexistent_strategy")


def test_learned_test_ranker_fit_and_rank() -> None:
    train_cands = [
        TestCandidate("t1", relevance_i=0.95, risk_r=0.8, reliability_q=0.99, duration_d=0.3, prior_fail_rate=0.2, coverage_score=0.9),
        TestCandidate("t2", relevance_i=0.10, risk_r=0.8, reliability_q=0.99, duration_d=5.0, prior_fail_rate=0.0, coverage_score=0.1),
        TestCandidate("t3", relevance_i=0.85, risk_r=0.7, reliability_q=0.95, duration_d=0.4, prior_fail_rate=0.1, coverage_score=0.8),
        TestCandidate("t4", relevance_i=0.05, risk_r=0.3, reliability_q=0.50, duration_d=8.0, prior_fail_rate=0.3, coverage_score=0.1),
    ] * 5
    y = [1, 0, 1, 0] * 5

    ranker = LearnedTestRanker(model_type="logistic_regression", random_state=42).fit(train_cands, y)
    test_cands = [
        TestCandidate("low", relevance_i=0.05, risk_r=0.4, reliability_q=0.95, duration_d=4.0),
        TestCandidate("high", relevance_i=0.95, risk_r=0.8, reliability_q=0.98, duration_d=0.2),
    ]
    ranked = ranker.rank(test_cands)
    assert [r.test_name for r in ranked] == ["high", "low"]


def test_pointwise_ranker_feature_subsetting_and_cost_modes() -> None:
    from ml.test_ranking import PointwiseTestRanker

    # Restrict strictly to static-only columns (`coverage_score` excluded!)
    ranker = PointwiseTestRanker(
        model_type="logistic_regression",
        feature_columns=("relevance_i", "log_duration"),
        random_state=42,
    )
    cands = [
        TestCandidate("a", relevance_i=0.9, risk_r=1.0, reliability_q=1.0, duration_d=0.5, coverage_score=0.0),
        TestCandidate("b", relevance_i=0.1, risk_r=1.0, reliability_q=1.0, duration_d=2.0, coverage_score=1.0),
    ] * 4
    X = ranker.candidates_to_frame(cands)
    assert list(X.columns) == ["relevance_i", "log_duration"]
    ranker.fit(cands, [1, 0] * 4)

    for mode in ("none", "raw", "dampened"):
        out = ranker.rank(cands[:2], cost_mode=mode)
        assert out[0].strategy == f"pointwise_logistic_regression_{mode}"
        assert out[0].test_name == "a"

    with pytest.raises(ValueError):
        PointwiseTestRanker(feature_columns=("nonexistent_col",))
    with pytest.raises(ValueError):
        ranker.rank(cands[:2], cost_mode="invalid")

    # Hybrid static+coverage heuristic gives coverage_score parity
    h_ranked = rank_tests(
        [
            TestCandidate("static_low_cov_hi", relevance_i=0.0, risk_r=1.0, reliability_q=1.0, duration_d=1.0, coverage_score=1.0),
            TestCandidate("static_low_cov_lo", relevance_i=0.2, risk_r=1.0, reliability_q=1.0, duration_d=1.0, coverage_score=0.0),
        ],
        strategy="hybrid_static_cov",
    )
    assert h_ranked[0].test_name == "static_low_cov_hi"
