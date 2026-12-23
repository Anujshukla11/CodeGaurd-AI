"""Two-stage provenance-aware test selection, diversity Stage-2, and tiered coverage fusion.

All functions keep the ENTIRE test suite in the returned order by placing
unreached tests into explicit fallback tiers (`no_silent_discard`).
Structural relationships (`syntax_direct` vs `inferred_heuristic`) and
historical co-changes (`co_change_count > 0`) occupy separate tiers and are
never collapsed together.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class CandidateArchRecord:
    """Per-test architectural and historical evidence relative to one code change."""

    test_name: str
    duration_seconds: float
    static_relevance: float
    dist_all: int  # -1 if unreachable within analyzed hop cap
    dist_syntax_only: int  # -1 if unreachable via syntax_direct-only edges
    weakest_provenance: str  # "syntax_direct", "inferred_heuristic", "none"
    direct_method_call_hit: bool = False
    direct_method_syntax_hit: bool = False
    is_mirror_test: bool = False
    co_change_count: int = 0
    co_change_jaccard: float = 0.0
    is_d4j_relevant: bool = False
    covered_impacted_prod: frozenset[str] = frozenset()


@dataclass(frozen=True)
class TwoStageDecision:
    """One ranked test with transparent Stage-1 tier and Stage-2 evidence."""

    test_name: str
    rank: int
    tier: int
    tier_label: str
    effective_dist: int
    duration_seconds: float
    newly_covered_components: int


def classify_stage1_tier(
    cand: CandidateArchRecord,
    max_hops: int = 2,
    include_inferred: bool = True,
    include_co_change: bool = False,
    coverage_mode: str = "none",
) -> tuple[int, str, int]:
    """Assign `(tier, tier_label, effective_dist)` without discarding any test.

    Args:
        cand: Candidate test evidence record.
        max_hops: Maximum reverse-dependency hop count (`>= 0`) for Stage-1 tiers.
        include_inferred: When True, inferred-only paths populate Tier 2 (strictly below
            `syntax_direct` Tiers 0–1). When False, they fall into fallback.
        include_co_change: When True, historical co-change tests not reached structurally
            populate Tier 3 (`cochange_separate`), strictly separated from structural tiers.
        coverage_mode:
            - `"none"`: ignore coarse coverage (`is_d4j_relevant`).
            - `"tiered_before_mirror"`: place coarse coverage after structural/co-change
              tiers and before naming mirror fallback.
            - `"tiered_after_mirror"`: place coarse coverage after naming mirror fallback
              and before unreached fallback.
    """
    if max_hops < 0:
        raise ValueError(f"max_hops must be >= 0, got {max_hops}")
    if coverage_mode not in ("none", "tiered_before_mirror", "tiered_after_mirror"):
        raise ValueError(f"Unknown coverage_mode: '{coverage_mode}'")

    # Tier 0: Direct changed class or direct syntax_direct changed-method call
    if cand.dist_syntax_only == 0 or cand.direct_method_syntax_hit:
        return 0, "direct_syntax_or_self", 0

    # Tier 1: syntax_direct structural/call impact within 1..max_hops
    if 1 <= cand.dist_syntax_only <= max_hops:
        return 1, "syntax_impact", cand.dist_syntax_only

    # Tier 2: inferred_heuristic impact within 0..max_hops (or inferred direct method call)
    if include_inferred:
        if cand.dist_all == 0 or (cand.direct_method_call_hit and cand.dist_all == -1):
            return 2, "inferred_impact", 0
        if 1 <= cand.dist_all <= max_hops:
            return 2, "inferred_impact", cand.dist_all

    # Tier 3: separate historical co-change candidates (never merged into structural tiers)
    if include_co_change and cand.co_change_count > 0:
        return 3, "cochange_separate", max_hops + 1

    if coverage_mode == "tiered_before_mirror":
        if cand.is_d4j_relevant:
            return 4, "coverage_secondary", max_hops + 2
        if cand.is_mirror_test:
            return 5, "mirror_fallback", max_hops + 2
    elif coverage_mode == "tiered_after_mirror":
        if cand.is_mirror_test:
            return 4, "mirror_fallback", max_hops + 2
        if cand.is_d4j_relevant:
            return 5, "coverage_secondary", max_hops + 2
    else:
        if cand.is_mirror_test:
            return 4, "mirror_fallback", max_hops + 2

    return 6, "unreached_fallback", max_hops + 3


def _tie_sort_value(
    cand: CandidateArchRecord,
    tie_break: str,
    rand_map: dict[str, float],
) -> float:
    if tie_break == "duration":
        return float(max(cand.duration_seconds, 1e-9))
    if tie_break == "random":
        return rand_map[cand.test_name]
    raise ValueError(f"Unsupported tie_break: '{tie_break}'")


def _greedy_diverse_order(
    pool: list[tuple[CandidateArchRecord, int, str, int]],
    tie_break: str,
    rand_map: dict[str, float],
    covered_already: set[str],
    respect_tier_and_dist: bool,
) -> list[tuple[CandidateArchRecord, int, str, int, int]]:
    """Order `pool` greedily by newly covered impacted prod classes, then base order."""
    remaining = list(pool)
    out: list[tuple[CandidateArchRecord, int, str, int, int]] = []

    while remaining:
        best_idx = -1
        best_key: tuple[int, int, int, float, str] | None = None
        best_gain = 0

        for idx, (cand, tier, label, eff_dist) in enumerate(remaining):
            gain = len(cand.covered_impacted_prod - covered_already)
            tie_val = _tie_sort_value(cand, tie_break, rand_map)
            if respect_tier_and_dist:
                key = (tier, eff_dist, -gain, tie_val, cand.test_name)
            else:
                # Across entire Stage-1 pool: prioritize new component coverage in round 1
                # (has_gain = 0 if gain > 0 else 1), then tier/dist/tie_break.
                key = (0 if gain > 0 else 1, -gain if gain > 0 else tier, eff_dist, tie_val, cand.test_name)
            if best_key is None or key < best_key:
                best_key = key
                best_idx = idx
                best_gain = gain

        chosen_cand, c_tier, c_label, c_dist = remaining.pop(best_idx)
        if best_gain > 0:
            covered_already.update(chosen_cand.covered_impacted_prod)
        out.append((chosen_cand, c_tier, c_label, c_dist, best_gain))
    return out


def rank_two_stage(
    candidates: Sequence[CandidateArchRecord],
    max_hops: int = 2,
    include_inferred: bool = True,
    include_co_change: bool = False,
    coverage_mode: str = "none",
    stage2_mode: str = "ordinary",
    tie_break: str = "duration",
    seed: int = 42,
) -> list[TwoStageDecision]:
    """Rank ALL candidate tests using Stage-1 impact tiering + Stage-2 ordering."""
    if stage2_mode not in ("ordinary", "dampened", "diverse_within_tier", "diverse_stage1_pool"):
        raise ValueError(f"Unsupported stage2_mode: '{stage2_mode}'")

    rng = np.random.default_rng(seed)
    rand_map = {c.test_name: float(rng.random()) for c in candidates}

    classified: list[tuple[CandidateArchRecord, int, str, int]] = []
    for c in candidates:
        tier, label, eff_dist = classify_stage1_tier(
            c,
            max_hops=max_hops,
            include_inferred=include_inferred,
            include_co_change=include_co_change,
            coverage_mode=coverage_mode,
        )
        classified.append((c, tier, label, eff_dist))

    ordered_tuples: list[tuple[CandidateArchRecord, int, str, int, int]] = []
    covered_already: set[str] = set()

    if stage2_mode == "ordinary":
        classified.sort(
            key=lambda it: (it[1], it[3], _tie_sort_value(it[0], tie_break, rand_map), it[0].test_name)
        )
        for cand, tier, label, eff_dist in classified:
            gain = len(cand.covered_impacted_prod - covered_already)
            if gain > 0:
                covered_already.update(cand.covered_impacted_prod)
            ordered_tuples.append((cand, tier, label, eff_dist, gain))
    elif stage2_mode == "dampened":
        def _damp_score(c: CandidateArchRecord) -> float:
            denom = 1.0 + math.log1p(max(c.duration_seconds, 0.0))
            return -(c.static_relevance / denom)

        classified.sort(
            key=lambda it: (it[1], it[3], _damp_score(it[0]), _tie_sort_value(it[0], tie_break, rand_map), it[0].test_name)
        )
        for cand, tier, label, eff_dist in classified:
            gain = len(cand.covered_impacted_prod - covered_already)
            if gain > 0:
                covered_already.update(cand.covered_impacted_prod)
            ordered_tuples.append((cand, tier, label, eff_dist, gain))
    elif stage2_mode == "diverse_within_tier":
        s1_pool = [it for it in classified if it[1] <= 3]
        fb_pool = [it for it in classified if it[1] > 3]
        ordered_tuples.extend(
            _greedy_diverse_order(s1_pool, tie_break, rand_map, covered_already, respect_tier_and_dist=True)
        )
        fb_pool.sort(
            key=lambda it: (it[1], it[3], _tie_sort_value(it[0], tie_break, rand_map), it[0].test_name)
        )
        for cand, tier, label, eff_dist in fb_pool:
            gain = len(cand.covered_impacted_prod - covered_already)
            if gain > 0:
                covered_already.update(cand.covered_impacted_prod)
            ordered_tuples.append((cand, tier, label, eff_dist, gain))
    else:
        # `diverse_stage1_pool`: optimize component diversity across the structural Stage-1 pool (tiers 0..2),
        # leaving co-change (tier 3) and fallback tiers strictly behind!
        s1_pool = [it for it in classified if it[1] <= 2]
        rest_pool = [it for it in classified if it[1] > 2]
        ordered_tuples.extend(
            _greedy_diverse_order(s1_pool, tie_break, rand_map, covered_already, respect_tier_and_dist=False)
        )
        rest_pool.sort(
            key=lambda it: (it[1], it[3], _tie_sort_value(it[0], tie_break, rand_map), it[0].test_name)
        )
        for cand, tier, label, eff_dist in rest_pool:
            gain = len(cand.covered_impacted_prod - covered_already)
            if gain > 0:
                covered_already.update(cand.covered_impacted_prod)
            ordered_tuples.append((cand, tier, label, eff_dist, gain))

    return [
        TwoStageDecision(
            test_name=cand.test_name,
            rank=idx,
            tier=tier,
            tier_label=label,
            effective_dist=eff_dist,
            duration_seconds=cand.duration_seconds,
            newly_covered_components=gain,
        )
        for idx, (cand, tier, label, eff_dist, gain) in enumerate(ordered_tuples, start=1)
    ]


def affected_component_coverage_at_budget(
    ordered_tests: Sequence[str],
    ordered_durations: Sequence[float],
    covered_by_test: dict[str, frozenset[str]],
    impacted_universe: set[str] | frozenset[str],
    budget_fraction: float,
) -> float:
    """Fraction of `impacted_universe` covered by tests executed within `budget_fraction`."""
    if not impacted_universe:
        return float("nan")
    costs = [max(float(d), 1e-9) for d in ordered_durations]
    limit = sum(costs) * budget_fraction
    elapsed = 0.0
    covered: set[str] = set()
    for tname, dur in zip(ordered_tests, costs):
        if elapsed + dur <= limit + 1e-12:
            elapsed += dur
            covered.update(covered_by_test.get(tname, frozenset()) & impacted_universe)
        else:
            break
    return float(len(covered) / len(impacted_universe))

