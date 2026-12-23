"""Unit tests for ml.test_ranking.two_stage (`T-021` `EXP-P-003`)."""

from __future__ import annotations

import pytest

from ml.test_ranking.two_stage import (
    CandidateArchRecord,
    affected_component_coverage_at_budget,
    classify_stage1_tier,
    rank_two_stage,
)


def _sample_candidates() -> list[CandidateArchRecord]:
    return [
        CandidateArchRecord(
            test_name="T_direct_syn",
            duration_seconds=1.0,
            static_relevance=0.9,
            dist_all=1,
            dist_syntax_only=1,
            weakest_provenance="syntax_direct",
            covered_impacted_prod=frozenset({"A"}),
        ),
        CandidateArchRecord(
            test_name="T_inferred",
            duration_seconds=0.1,
            static_relevance=0.5,
            dist_all=1,
            dist_syntax_only=-1,
            weakest_provenance="inferred_heuristic",
            covered_impacted_prod=frozenset({"A"}),
        ),
        CandidateArchRecord(
            test_name="T_cochange",
            duration_seconds=0.1,
            static_relevance=0.0,
            dist_all=-1,
            dist_syntax_only=-1,
            weakest_provenance="none",
            co_change_count=3,
            co_change_jaccard=0.5,
            covered_impacted_prod=frozenset(),
        ),
        CandidateArchRecord(
            test_name="T_coarse_cov",
            duration_seconds=0.05,
            static_relevance=0.0,
            dist_all=-1,
            dist_syntax_only=-1,
            weakest_provenance="none",
            is_d4j_relevant=True,
            covered_impacted_prod=frozenset(),
        ),
        CandidateArchRecord(
            test_name="T_mirror",
            duration_seconds=0.2,
            static_relevance=0.65,
            dist_all=-1,
            dist_syntax_only=-1,
            weakest_provenance="none",
            is_mirror_test=True,
            covered_impacted_prod=frozenset({"A"}),
        ),
        CandidateArchRecord(
            test_name="T_far_h3",
            duration_seconds=0.05,
            static_relevance=0.2,
            dist_all=3,
            dist_syntax_only=3,
            weakest_provenance="syntax_direct",
            covered_impacted_prod=frozenset(),
        ),
    ]


def test_tier_separation_no_silent_discard_and_tiered_coverage() -> None:
    cands = _sample_candidates()
    decisions = rank_two_stage(
        cands,
        max_hops=2,
        include_inferred=True,
        include_co_change=True,
        coverage_mode="tiered_after_mirror",
        stage2_mode="ordinary",
        tie_break="duration",
    )
    # Zero silent discards
    names = [d.test_name for d in decisions]
    assert len(names) == len(cands)
    assert set(names) == {c.test_name for c in cands}

    # Strict provenance & separation ordering: syntax_direct > inferred > cochange > mirror > cov > fallback
    assert names == [
        "T_direct_syn",
        "T_inferred",
        "T_cochange",
        "T_mirror",
        "T_coarse_cov",
        "T_far_h3",
    ]

    # Increasing max_hops to 3 promotes T_far_h3 into Tier 1 (syntax_impact), ahead of inferred
    h3 = rank_two_stage(cands, max_hops=3, include_inferred=True, include_co_change=False)
    assert [d.test_name for d in h3][:2] == ["T_direct_syn", "T_far_h3"]

    # Turning off include_inferred moves T_inferred into fallback (never dropped!)
    tier_no_inf, label_no_inf, _ = classify_stage1_tier(cands[1], max_hops=2, include_inferred=False)
    assert tier_no_inf == 6
    assert label_no_inf == "unreached_fallback"

    with pytest.raises(ValueError):
        classify_stage1_tier(cands[0], max_hops=-1)


def test_diversity_stage1_pool_covers_distinct_components_first() -> None:
    cands = [
        CandidateArchRecord("T_A_fast1", 0.1, 0.8, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
        CandidateArchRecord("T_A_fast2", 0.11, 0.8, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
        CandidateArchRecord("T_B_hop2", 0.3, 0.6, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
        CandidateArchRecord("T_unreached", 0.05, 0.0, -1, -1, "none", covered_impacted_prod=frozenset()),
    ]
    ord_res = [d.test_name for d in rank_two_stage(cands, max_hops=2, stage2_mode="ordinary", tie_break="duration")]
    div_res = [d.test_name for d in rank_two_stage(cands, max_hops=2, stage2_mode="diverse_stage1_pool", tie_break="duration")]

    # Ordinary executes both A tests before B; diversity covers A and B first on same Stage-1 pool!
    assert ord_res == ["T_A_fast1", "T_A_fast2", "T_B_hop2", "T_unreached"]
    assert div_res == ["T_A_fast1", "T_B_hop2", "T_A_fast2", "T_unreached"]

    cov_map = {c.test_name: c.covered_impacted_prod for c in cands}
    cov_ord = affected_component_coverage_at_budget(ord_res, [0.1, 0.11, 0.3, 0.05], cov_map, {"A", "B"}, 0.80)
    cov_div = affected_component_coverage_at_budget(div_res, [0.1, 0.3, 0.11, 0.05], cov_map, {"A", "B"}, 0.80)
    assert cov_ord == 0.5  # 0.1 + 0.11 = 0.21 <= 0.448; T_B_hop2 pushed over budget
    assert cov_div == 1.0  # 0.1 + 0.30 = 0.40 <= 0.448; both A and B covered!

