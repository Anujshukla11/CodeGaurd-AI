"""Unit & adversarial failure-safety tests for T-023 (`ml/failure_analysis`, `explainability`, `exp_f_001_harness`).

NOTE: These are fast synthetic unit tests ONLY. The full `EXP-F-001` benchmark is NOT run here.
"""

from __future__ import annotations

import numpy as np
import pytest

from benchmark.evaluation.exp_f_001_harness import (
    BugScenarioData,
    SCENARIO_NAMES,
    compute_triage_macro_metrics,
    evaluate_episode_policy,
    simulate_bug_episode,
    tune_lopo_p4_thresholds,
)
from ml.explainability import explain_ranking_decision, explain_triage_decision
from ml.failure_analysis import CausalOutageState, FailureContext, PolicyConfig, run_build_triage
from ml.failure_analysis.triage import triage_single_failure
from ml.test_ranking.two_stage import CandidateArchRecord
from ml.test_reliability.sequential import SequentialReliabilityEstimator


def _flaky_estimator(n_stable: int = 16, n_flaky: int = 24) -> SequentialReliabilityEstimator:
    est = SequentialReliabilityEstimator(prior_flaky_prob=0.05, prior_strength_kappa=5.0)
    est.update_batch_counts(n_stable, n_flaky)
    return est


def test_adversarial_fail_to_fail_on_very_flaky_test_stays_regression_and_spares_q() -> None:
    est = _flaky_estimator(n_stable=16, n_flaky=24)  # ~60% flaky history!
    before = est.estimate()
    assert before.p_flaky_mean > 0.50

    ctx = FailureContext(
        test_name="com.app.FlakyRegressionTest",
        duration_seconds=0.5,
        is_changed_code_coverer=True,
        is_sole_coverer=True,
        reliability=before,
        observed_executed_so_far=5,
        observed_failures_so_far=1,
    )
    cfg = PolicyConfig(policy_name="P4_selective_rerun_calibrated", k_max_reruns=1, use_canary_probe=False)
    dec, cost = triage_single_failure(
        ctx=ctx,
        cfg=cfg,
        rerun_fn=lambda _t, _a: True,  # Fail -> Fail (deterministic regression!)
        remaining_rerun_budget=2.0,
        outage_state=CausalOutageState(),
        estimator=est,
    )
    after = est.estimate()

    assert dec.classification == "regression_associated"
    assert dec.initial_failure_recorded is True
    assert dec.suppressed_without_alert is False
    assert dec.requires_review is True
    assert dec.sole_coverer_warning is True
    assert dec.num_reruns_executed == 1
    assert cost == pytest.approx(0.5)
    # Fail -> Fail must NEVER increment flaky evidence or degrade Q(t)
    assert after.n_flaky_events == before.n_flaky_events
    assert after.n_deterministic_fail_events == before.n_deterministic_fail_events + 1
    assert after.q_reliability_mean == before.q_reliability_mean


def test_adversarial_fail_to_pass_and_sole_coverer_never_erase_initial_failure() -> None:
    est = _flaky_estimator(n_stable=20, n_flaky=10)
    rel = est.estimate()
    ctx = FailureContext("com.app.SoleCovererTest", 0.3, True, True, rel, 3, 1)

    # P2 flag-only without rerun MUST keep sole coverer as inconclusive (never silently dismissed!)
    dec_p2, _ = triage_single_failure(
        ctx, PolicyConfig(policy_name="P2_nonpunitive_flag_no_rerun"), lambda _t, _a: False, 0.0, CausalOutageState()
    )
    assert dec_p2.classification == "inconclusive"
    assert dec_p2.initial_failure_recorded is True
    assert dec_p2.suppressed_without_alert is False
    assert dec_p2.sole_coverer_warning is True

    # P4 with Fail->Pass flip labels flaky_candidate BUT retains initial failure + sole_coverer_warning!
    dec_p4, cost = triage_single_failure(
        ctx,
        PolicyConfig(policy_name="P4_selective_rerun_calibrated", use_canary_probe=False),
        lambda _t, _a: False,  # flips to Pass
        1.0,
        CausalOutageState(),
        estimator=est,
    )
    assert dec_p4.classification == "flaky_candidate"
    assert dec_p4.initial_failure_recorded is True
    assert dec_p4.suppressed_without_alert is False
    assert dec_p4.requires_review is True
    assert dec_p4.sole_coverer_warning is True
    assert cost == pytest.approx(0.3)

    # Explainability reflects exact underlying fields and never claims "confirmed benign"
    expl = explain_triage_decision(dec_p4, est.estimate())
    assert expl.signal_breakdown["sole_coverer_warning"] is True
    assert expl.signal_breakdown["initial_failure_recorded"] is True
    assert "NOT confirmed benign" in expl.uncertainty_note


def test_cold_start_and_budget_exhaustion_emit_inconclusive_and_cap_total_cost() -> None:
    cold_est = SequentialReliabilityEstimator(prior_flaky_prob=0.04, prior_strength_kappa=5.0)
    cold_rel = cold_est.estimate()
    assert cold_rel.evidence_tier == "cold_start"

    ctx = FailureContext("com.app.NewTest", 5.0, True, False, cold_rel, 1, 1)
    # Rerun budget (1.0s) < test duration (5.0s) -> must NOT drop or exceed cap!
    dec_p4, spent = triage_single_failure(
        ctx,
        PolicyConfig(policy_name="P4_selective_rerun_calibrated", rerun_uncertainty_threshold=0.10, use_canary_probe=False),
        lambda _t, _a: True,
        1.0,
        CausalOutageState(),
    )
    assert dec_p4.classification == "inconclusive"
    assert dec_p4.initial_failure_recorded is True
    assert dec_p4.suppressed_without_alert is False
    assert dec_p4.num_reruns_executed == 0
    assert spent == 0.0
    assert any("rerun_budget_exhausted" in r for r in dec_p4.evidence_reasons)

    # Build-level total cost strictly bounded by primary_budget + rerun_budget
    rel_map = {f"T{i}": cold_rel for i in range(4)}
    durs = {"T0": 2.0, "T1": 2.0, "T2": 2.0, "T3": 0.1}  # T3 is fastest, executed LAST
    res = run_build_triage(
        ordered_tests=["T0", "T1", "T2", "T3"],
        durations=durs,
        initial_failed_tests={"T0", "T1", "T2", "T3"},
        rerun_fn=lambda _t, _a: True,
        reliability_by_test=rel_map,
        cfg=PolicyConfig(policy_name="P4_selective_rerun_calibrated", canary_min_observed_exec=3, canary_min_observed_fails=3),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=2.5,
    )
    assert res["total_cost_seconds"] <= 12.5 + 1e-9
    # Causal canary MUST choose from ALREADY-failed {T0, T1, T2} — NEVER future T3 (0.1s)!
    assert res["canary_probed"] is True
    assert res["canary_test_name"] in {"T0", "T1", "T2"}
    assert res["canary_test_name"] != "T3"
    assert res["num_reruns"] >= 1


def test_lopo_threshold_tuning_never_sees_held_out_project() -> None:
    def _make_bug(proj: str, bid: int) -> BugScenarioData:
        return BugScenarioData(
            project=proj,
            bug_id=bid,
            candidates=(
                CandidateArchRecord(f"{proj}.T0", 0.5, 0.9, 1, 1, "syntax_direct"),
                CandidateArchRecord(f"{proj}.T1", 0.5, 0.2, -1, -1, "none"),
                CandidateArchRecord(f"{proj}.T2", 0.5, 0.1, -1, -1, "none"),
            ),
            fault_tests=frozenset({f"{proj}.T0"}),
        )

    bugs = [_make_bug("P1", 1), _make_bug("P2", 1), _make_bug("P3_held", 1)]
    emp = np.array([0.05, 0.15, 0.25])
    ep_map = {
        (b.project, b.bug_id): [simulate_bug_episode(b, "S2_adversarial_25pct_fault_flaky", emp, seed=42)]
        for b in bugs
    }
    train_only = [b for b in bugs if b.project != "P3_held"]

    # Explicit assertion rejects accidental inclusion of held-out project
    with pytest.raises(AssertionError):
        tune_lopo_p4_thresholds(bugs, ep_map, [0.05], [0.20], 1.0, 0.5, 5.0, 1.0, 0.0365, held_out_project="P3_held")

    thr_a = tune_lopo_p4_thresholds(train_only, ep_map, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365, "P3_held")
    # Mutating held-out project episode radically MUST NOT change selected thresholds
    ep_map_mut = dict(ep_map)
    ep_map_mut[("P3_held", 1)] = [simulate_bug_episode(bugs[2], "S5_correlated_env_outage", emp, seed=999)]
    thr_b = tune_lopo_p4_thresholds(train_only, ep_map_mut, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365, "P3_held")
    assert thr_a == thr_b


def test_mini_synthetic_harness_all_scenarios_interior_q_and_explain_ranking() -> None:
    bug = BugScenarioData(
        project="Syn",
        bug_id=1,
        candidates=(
            CandidateArchRecord("Syn.T0", 0.4, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("Syn.T1", 0.3, 0.5, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
            CandidateArchRecord("Syn.T2", 0.2, 0.0, -1, -1, "none"),
            CandidateArchRecord("Syn.T3", 0.2, 0.0, -1, -1, "none"),
        ),
        fault_tests=frozenset({"Syn.T0"}),
    )
    emp = np.array([0.05, 0.20, 0.35])
    for sc in SCENARIO_NAMES:
        ep = simulate_bug_episode(bug, sc, emp, seed=42, n_prior_builds=15)
        assert ep.is_simulated is True
        # Known latent reliability MUST stay strictly interior in (0, 1)
        assert all(0.0 < q < 1.0 for q in ep.q_latent.values())
        m = evaluate_episode_policy(
            bug, ep, PolicyConfig(policy_name="P4_selective_rerun_calibrated"), primary_budget_frac=1.0, rerun_budget_frac=0.5
        )
        assert m["total_cost_frac"] <= 1.5 + 1e-9
        tri = compute_triage_macro_metrics(m["triage_pairs"])  # type: ignore[arg-type]
        assert tri["n_decisions"] >= 1

    # Deterministic ranking explanation check
    rank_expl = explain_ranking_decision("Syn.T0", 1, "syntax_impact", 0.9, "syntax_direct", 0.4)
    assert "reliability_history" in rank_expl.missing_inputs
    assert rank_expl.signal_breakdown["provenance"] == "syntax_direct"
