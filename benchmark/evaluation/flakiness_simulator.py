"""Controlled semi-synthetic flakiness injection for joint prioritisation experiments (`D-003`).

All outputs produced by this module are explicitly tagged as simulated joint runs
(`is_simulated=True`) and must never be reported as observed real-world Defects4J flakiness.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SimulatedSuiteRun:
    """Simulated execution outcomes for a test suite combining real faults with injected flakiness."""

    is_simulated: bool
    flakiness_prevalence: float
    seed: int
    flaky_candidate_tests: frozenset[str]
    flaky_failed_tests: frozenset[str]
    true_fault_tests: frozenset[str]
    true_reliability_q: dict[str, float]


def simulate_flaky_suite_outcomes(
    test_names: list[str],
    true_fault_tests: set[str],
    flakiness_prevalence: float = 0.05,
    empirical_fail_rates: np.ndarray | None = None,
    seed: int = 42,
) -> SimulatedSuiteRun:
    """Inject stochastic non-regression flaky failures onto non-fault-exposing tests.

    Args:
        test_names: Candidate test identifiers in the suite.
        true_fault_tests: Real regression-exposing tests (kept deterministic).
        flakiness_prevalence: Fraction of non-fault tests designated as flaky candidates.
        empirical_fail_rates: Optional array of empirical failure rates `NumFailingRuns / 10000`
            sampled from FlakeFlagger's flaky tests (`IsFlaky == 1`). If omitted, uses a
            conservative Beta-like default distribution over `(0.02, 0.35)`.
        seed: Random seed for exact reproducibility.
    """
    if not (0.0 <= flakiness_prevalence <= 1.0):
        raise ValueError(f"flakiness_prevalence must be in [0, 1], got {flakiness_prevalence}")

    rng = np.random.default_rng(seed)
    eligible = [t for t in test_names if t not in true_fault_tests]
    n_flaky = int(round(len(eligible) * flakiness_prevalence))

    flaky_candidates: set[str] = set()
    if n_flaky > 0 and eligible:
        chosen = rng.choice(eligible, size=min(n_flaky, len(eligible)), replace=False)
        flaky_candidates = set(str(c) for c in chosen)

    if empirical_fail_rates is not None and len(empirical_fail_rates) > 0:
        valid_rates = np.clip(np.asarray(empirical_fail_rates, dtype=float), 0.001, 0.999)
    else:
        valid_rates = None

    true_q: dict[str, float] = {}
    flaky_failed: set[str] = set()
    for t in test_names:
        if t in flaky_candidates:
            if valid_rates is not None:
                p_fail = float(rng.choice(valid_rates))
            else:
                p_fail = float(rng.uniform(0.02, 0.35))
            true_q[t] = 1.0 - p_fail
            if rng.uniform(0.0, 1.0) < p_fail:
                flaky_failed.add(t)
        else:
            true_q[t] = 1.0

    return SimulatedSuiteRun(
        is_simulated=True,
        flakiness_prevalence=flakiness_prevalence,
        seed=seed,
        flaky_candidate_tests=frozenset(flaky_candidates),
        flaky_failed_tests=frozenset(flaky_failed),
        true_fault_tests=frozenset(true_fault_tests),
        true_reliability_q=true_q,
    )
