"""Standard regression test prioritisation, cost-aware, and budget evaluation metrics."""

from __future__ import annotations

import math
from typing import Sequence


def apfd(ordered_tests: Sequence[str], fault_tests: set[str]) -> float:
    """Compute Average Percentage of Faults Detected (Rothermel et al., 2001).

    Assumes each entry in `fault_tests` represents a distinct triggering test/fault
    in the 100% full-suite ordering. Returns NaN when `ordered_tests` or `fault_tests` is empty.
    """
    n = len(ordered_tests)
    present_faults = [t for t in ordered_tests if t in fault_tests]
    if n == 0 or not fault_tests:
        return float("nan")
    # If a fault test is absent from ordered_tests, assign worst position n + 1
    rank_by_test = {t: idx for idx, t in enumerate(ordered_tests, start=1)}
    tf_sum = sum(rank_by_test.get(ft, n + 1) for ft in fault_tests)
    m = len(fault_tests)
    _ = present_faults
    return float(1.0 - (tf_sum / (n * m)) + (1.0 / (2.0 * n)))


def apfd_c(
    ordered_tests: Sequence[str],
    ordered_durations: Sequence[float],
    fault_tests: set[str],
) -> float:
    """Compute cost-cognizant APFDc weighted by test execution durations (Elbaum et al., 2001)."""
    if len(ordered_tests) != len(ordered_durations):
        raise ValueError("ordered_tests and ordered_durations must have identical length.")
    n = len(ordered_tests)
    if n == 0 or not fault_tests:
        return float("nan")

    costs = [max(float(d), 1e-9) for d in ordered_durations]
    total_cost = sum(costs)
    if total_cost <= 0.0:
        return float("nan")

    # Suffix cumulative sums so cost_from(tf_idx) = sum_{j >= tf_idx} costs[j]
    suffix = [0.0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix[i] = suffix[i + 1] + costs[i]

    idx_by_test = {t: i for i, t in enumerate(ordered_tests)}
    numerator = 0.0
    for ft in fault_tests:
        pos = idx_by_test.get(ft)
        if pos is not None:
            numerator += suffix[pos] - 0.5 * costs[pos]

    return float(numerator / (total_cost * len(fault_tests)))


def recall_at_budget(
    ordered_tests: Sequence[str],
    ordered_durations: Sequence[float],
    fault_tests: set[str],
    budget_fraction: float,
) -> float:
    """Fraction of `fault_tests` executed within `budget_fraction` of total suite duration."""
    if len(ordered_tests) != len(ordered_durations):
        raise ValueError("ordered_tests and ordered_durations must have identical length.")
    if not (0.0 <= budget_fraction <= 1.0):
        raise ValueError(f"budget_fraction must be in [0, 1], got {budget_fraction}")
    if not ordered_tests or not fault_tests:
        return float("nan")

    costs = [max(float(d), 1e-9) for d in ordered_durations]
    budget_limit = sum(costs) * budget_fraction
    elapsed = 0.0
    detected: set[str] = set()
    for test_name, dur in zip(ordered_tests, costs):
        if elapsed + dur <= budget_limit + 1e-12:
            elapsed += dur
            if test_name in fault_tests:
                detected.add(test_name)
        else:
            break
    return float(len(detected) / len(fault_tests))


def time_to_first_fault(
    ordered_tests: Sequence[str],
    ordered_durations: Sequence[float],
    fault_tests: set[str],
) -> float | None:
    """Cumulative execution duration until the first fault-exposing test completes."""
    if len(ordered_tests) != len(ordered_durations):
        raise ValueError("ordered_tests and ordered_durations must have identical length.")
    elapsed = 0.0
    for test_name, dur in zip(ordered_tests, ordered_durations):
        elapsed += max(float(dur), 0.0)
        if test_name in fault_tests:
            return float(elapsed)
    return None


def ndcg_at_k(
    ordered_tests: Sequence[str],
    relevance_labels: dict[str, float],
    k: int,
) -> float:
    """Compute Normalized Discounted Cumulative Gain at rank cutoff K."""
    if k <= 0:
        raise ValueError(f"k must be positive, got {k}")
    if not ordered_tests or not relevance_labels:
        return 0.0

    dcg = 0.0
    for rank_idx, test_name in enumerate(ordered_tests[:k], start=1):
        rel = float(relevance_labels.get(test_name, 0.0))
        if rel > 0.0:
            dcg += rel / math.log2(rank_idx + 1)

    ideal_rels = sorted((float(v) for v in relevance_labels.values() if v > 0.0), reverse=True)[:k]
    idcg = sum(rel / math.log2(rank_idx + 1) for rank_idx, rel in enumerate(ideal_rels, start=1))
    if idcg <= 0.0:
        return 0.0
    return float(dcg / idcg)


def wasted_flaky_failures_before_first_fault(
    ordered_tests: Sequence[str],
    flaky_failed_tests: set[str],
    fault_tests: set[str],
) -> int:
    """Count non-regression flaky failures encountered before the first true regression test."""
    wasted = 0
    for test_name in ordered_tests:
        if test_name in fault_tests:
            break
        if test_name in flaky_failed_tests:
            wasted += 1
    return wasted


def evaluate_prioritization_order(
    ordered_tests: Sequence[str],
    ordered_durations: Sequence[float],
    fault_tests: set[str],
    budgets: tuple[float, ...] = (0.10, 0.25, 0.50),
    flaky_failed_tests: set[str] | None = None,
) -> dict[str, float | int | None]:
    """Compute standard suite of prioritisation, budget, and flaky-triage metrics."""
    rel_labels = {ft: 1.0 for ft in fault_tests}
    total_dur = float(sum(max(float(d), 0.0) for d in ordered_durations))
    ttff = time_to_first_fault(ordered_tests, ordered_durations, fault_tests)

    metrics: dict[str, float | int | None] = {
        "apfd": apfd(ordered_tests, fault_tests),
        "apfd_c": apfd_c(ordered_tests, ordered_durations, fault_tests),
        "ndcg_at_5": ndcg_at_k(ordered_tests, rel_labels, 5),
        "ndcg_at_10": ndcg_at_k(ordered_tests, rel_labels, 10),
        "ndcg_at_20": ndcg_at_k(ordered_tests, rel_labels, 20),
        "ttff_seconds": ttff,
        "ttff_fraction": (ttff / total_dur) if (ttff is not None and total_dur > 0.0) else None,
    }
    for b in budgets:
        pct = int(round(b * 100))
        metrics[f"recall_at_{pct}pct"] = recall_at_budget(
            ordered_tests, ordered_durations, fault_tests, b
        )
    if flaky_failed_tests is not None:
        metrics["wasted_flaky_before_first_fault"] = wasted_flaky_failures_before_first_fault(
            ordered_tests, flaky_failed_tests, fault_tests
        )
    return metrics
