"""Controlled semi-synthetic flakiness injection for joint prioritisation experiments (`D-003`).

All outputs produced by this module are explicitly tagged as simulated joint runs
(`is_simulated=True`) and must never be reported as observed real-world Defects4J flakiness.

Updated (`T-018`, `ISS-004`): Removes the unrealistic default assumption that true
fault-detecting tests can never be flaky. Supports explicit comparison scenarios:
- `clean_separation_ref` (`allow_flaky_fault_tests=False`): legacy optimistic upper bound.
- `uniform_overlap` (`allow_flaky_fault_tests=True`): fault tests share suite flaky rate.
- `adversarial_fault_flaky` (`fault_flaky_rate` override): elevated flakiness among fault tests.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class SimulatedSuiteRun:
    """Simulated execution outcomes combining real faults with injected flaky candidates."""

    is_simulated: bool
    flakiness_prevalence: float
    seed: int
    flaky_candidate_tests: frozenset[str]
    flaky_failed_tests: frozenset[str]
    true_fault_tests: frozenset[str]
    true_reliability_q: dict[str, float]
    scenario_name: str = "uniform_overlap"
    allow_flaky_fault_tests: bool = True
    flaky_fault_tests: frozenset[str] = frozenset()


def simulate_flaky_suite_outcomes(
    test_names: list[str],
    true_fault_tests: set[str],
    flakiness_prevalence: float = 0.05,
    empirical_fail_rates: np.ndarray | None = None,
    seed: int = 42,
    allow_flaky_fault_tests: bool = True,
    fault_flaky_rate: float | None = None,
    scenario_name: str | None = None,
) -> SimulatedSuiteRun:
    """Inject stochastic flakiness onto a test suite with explicit overlap control.

    When a true fault-exposing test is also designated as flaky (`allow_flaky_fault_tests=True`),
    its historical `true_reliability_q[t] = 1 - p_fail` reflects intermittent past failures,
    while in the current regression build it still deterministically exposes the true fault
    (and is excluded from `flaky_failed_tests`, which tracks non-regression false alarms only).
    """
    if not (0.0 <= flakiness_prevalence <= 1.0):
        raise ValueError(f"flakiness_prevalence must be in [0, 1], got {flakiness_prevalence}")
    if fault_flaky_rate is not None and not (0.0 <= fault_flaky_rate <= 1.0):
        raise ValueError(f"fault_flaky_rate must be in [0, 1], got {fault_flaky_rate}")

    rng = np.random.default_rng(seed)
    unique_names = list(dict.fromkeys(test_names))
    non_fault = [t for t in unique_names if t not in true_fault_tests]
    fault_list = [t for t in unique_names if t in true_fault_tests]

    flaky_candidates: set[str] = set()
    if fault_flaky_rate is not None:
        eff_scenario = scenario_name or "adversarial_fault_flaky"
        n_nf = int(round(len(non_fault) * flakiness_prevalence))
        if n_nf > 0 and non_fault:
            chosen_nf = rng.choice(non_fault, size=min(n_nf, len(non_fault)), replace=False)
            flaky_candidates.update(str(c) for c in chosen_nf)
        # Draw each fault test independently with probability `fault_flaky_rate`
        for ft in fault_list:
            if rng.uniform(0.0, 1.0) < fault_flaky_rate:
                flaky_candidates.add(ft)
        eff_allow = True
    elif allow_flaky_fault_tests:
        eff_scenario = scenario_name or "uniform_overlap"
        n_flaky = int(round(len(unique_names) * flakiness_prevalence))
        if n_flaky > 0 and unique_names:
            chosen = rng.choice(unique_names, size=min(n_flaky, len(unique_names)), replace=False)
            flaky_candidates.update(str(c) for c in chosen)
        eff_allow = True
    else:
        eff_scenario = scenario_name or "clean_separation_ref"
        n_flaky = int(round(len(non_fault) * flakiness_prevalence))
        if n_flaky > 0 and non_fault:
            chosen = rng.choice(non_fault, size=min(n_flaky, len(non_fault)), replace=False)
            flaky_candidates.update(str(c) for c in chosen)
        eff_allow = False

    if empirical_fail_rates is not None and len(empirical_fail_rates) > 0:
        valid_rates = np.clip(np.asarray(empirical_fail_rates, dtype=float), 0.001, 0.999)
    else:
        valid_rates = None

    true_q: dict[str, float] = {}
    flaky_failed: set[str] = set()
    for t in unique_names:
        if t in flaky_candidates:
            p_fail = float(rng.choice(valid_rates)) if valid_rates is not None else float(rng.uniform(0.02, 0.35))
            true_q[t] = 1.0 - p_fail
            if t not in true_fault_tests and rng.uniform(0.0, 1.0) < p_fail:
                flaky_failed.add(t)
        else:
            true_q[t] = 1.0

    flaky_faults = frozenset(flaky_candidates & set(true_fault_tests))
    return SimulatedSuiteRun(
        is_simulated=True,
        flakiness_prevalence=flakiness_prevalence,
        seed=seed,
        flaky_candidate_tests=frozenset(flaky_candidates),
        flaky_failed_tests=frozenset(flaky_failed),
        true_fault_tests=frozenset(true_fault_tests),
        true_reliability_q=true_q,
        scenario_name=eff_scenario,
        allow_flaky_fault_tests=eff_allow,
        flaky_fault_tests=flaky_faults,
    )
