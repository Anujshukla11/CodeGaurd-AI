"""Unit tests for benchmark.evaluation metrics and flakiness simulator."""

from __future__ import annotations

import numpy as np
import pytest

from benchmark.evaluation import (
    apfd,
    apfd_c,
    evaluate_prioritization_order,
    ndcg_at_k,
    recall_at_budget,
    simulate_flaky_suite_outcomes,
    time_to_first_fault,
    wasted_flaky_failures_before_first_fault,
)


def test_apfd_and_apfd_c_identity_and_cost_sensitivity() -> None:
    tests = ["t1", "t2", "t3", "t4", "t5"]
    faults = {"t1", "t3"}
    # Hand calculation: 1 - (1 + 3) / (5 * 2) + 1 / 10 = 1 - 0.4 + 0.1 = 0.70
    assert apfd(tests, faults) == pytest.approx(0.70)

    # With equal durations, APFDc equals APFD identically
    equal_durs = [2.0, 2.0, 2.0, 2.0, 2.0]
    assert apfd_c(tests, equal_durs, faults) == pytest.approx(0.70)

    # Placing a fast fault first yields strictly higher APFDc than slow-first
    fast_first = apfd_c(["t1", "t2", "t3"], [0.5, 5.0, 5.0], {"t1"})
    slow_first = apfd_c(["t2", "t3", "t1"], [5.0, 5.0, 0.5], {"t1"})
    assert fast_first > slow_first


def test_budget_recall_ttff_ndcg_and_flaky_waste() -> None:
    tests = ["t_flaky", "t_fast_fault", "t_other", "t_late_fault"]
    durs = [1.0, 2.0, 3.0, 4.0]  # total = 10.0
    faults = {"t_fast_fault", "t_late_fault"}
    flaky_fails = {"t_flaky"}

    # At 30% budget (<= 3.0s), t_flaky (1s) + t_fast_fault (2s) run -> 1 of 2 faults = 0.5
    assert recall_at_budget(tests, durs, faults, 0.30) == pytest.approx(0.5)
    assert recall_at_budget(tests, durs, faults, 0.25) == pytest.approx(0.0)
    assert recall_at_budget(tests, durs, faults, 1.0) == pytest.approx(1.0)

    assert time_to_first_fault(tests, durs, faults) == pytest.approx(3.0)
    assert wasted_flaky_failures_before_first_fault(tests, flaky_fails, faults) == 1
    assert ndcg_at_k(tests, {"t_fast_fault": 1.0, "t_late_fault": 1.0}, k=4) > 0.5

    summary = evaluate_prioritization_order(
        tests, durs, faults, budgets=(0.10, 0.30, 0.50), flaky_failed_tests=flaky_fails
    )
    assert summary["recall_at_30pct"] == pytest.approx(0.5)
    assert summary["wasted_flaky_before_first_fault"] == 1


def test_simulate_flaky_suite_outcomes_flags_simulation_and_preserves_faults() -> None:
    tests = [f"t{i}" for i in range(40)]
    faults = {"t0", "t1"}
    sim1 = simulate_flaky_suite_outcomes(
        test_names=tests,
        true_fault_tests=faults,
        flakiness_prevalence=0.20,
        empirical_fail_rates=np.array([0.5, 0.8]),
        seed=7,
        allow_flaky_fault_tests=False,
    )
    sim2 = simulate_flaky_suite_outcomes(
        test_names=tests,
        true_fault_tests=faults,
        flakiness_prevalence=0.20,
        empirical_fail_rates=np.array([0.5, 0.8]),
        seed=7,
        allow_flaky_fault_tests=False,
    )
    assert sim1.is_simulated is True
    assert sim1.scenario_name == "clean_separation_ref"
    assert sim1.flaky_candidate_tests == sim2.flaky_candidate_tests
    assert sim1.flaky_failed_tests == sim2.flaky_failed_tests
    assert sim1.flaky_candidate_tests.isdisjoint(faults)
    assert sim1.true_reliability_q["t0"] == 1.0


def test_simulate_flaky_overlap_and_adversarial_fault_flaky_modes() -> None:
    tests = [f"t{i}" for i in range(20)]
    faults = {"t0", "t1", "t2"}

    # Adversarial mode with fault_flaky_rate=1.0 guarantees all fault tests can be flaky
    adv = simulate_flaky_suite_outcomes(
        test_names=tests,
        true_fault_tests=faults,
        flakiness_prevalence=0.10,
        empirical_fail_rates=np.array([0.3]),
        seed=42,
        fault_flaky_rate=1.0,
    )
    assert adv.scenario_name == "adversarial_fault_flaky"
    assert adv.allow_flaky_fault_tests is True
    assert adv.flaky_fault_tests == frozenset(faults)
    for ft in faults:
        assert adv.true_reliability_q[ft] == pytest.approx(0.7)
    # Fault tests still count as true faults, not false-alarm flaky_failed_tests
    assert adv.flaky_failed_tests.isdisjoint(faults)

    # Default uniform_overlap allows fault tests into the flaky draw pool
    uni = simulate_flaky_suite_outcomes(
        test_names=tests,
        true_fault_tests=faults,
        flakiness_prevalence=1.0,
        empirical_fail_rates=np.array([0.2]),
        seed=42,
    )
    assert uni.scenario_name == "uniform_overlap"
    assert uni.flaky_fault_tests == frozenset(faults)

