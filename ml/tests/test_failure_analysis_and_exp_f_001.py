"""Comprehensive unit, leakage, canary, reproducibility & adversarial tests for `T-023`.

NOTE: These tests use fast synthetic fixtures and a tiny temp YAML config ONLY.
The full `EXP-F-001` benchmark is NOT executed here.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from benchmark.evaluation.exp_f_001_harness import (
    BugScenarioData,
    EvalCache,
    SCENARIO_NAMES,
    SimulatedBugEpisode,
    compute_static_sole_coverers,
    compute_triage_macro_metrics,
    evaluate_episode_policy,
    simulate_bug_episode,
    tune_lopo_policy_thresholds,
    tune_lopo_p4_thresholds,
)
from ml.explainability import explain_ranking_decision, explain_triage_decision
from ml.failure_analysis import CausalOutageState, FailureContext, PolicyConfig, run_build_triage
from ml.failure_analysis.triage import triage_single_failure
from ml.test_ranking.two_stage import CandidateArchRecord
from ml.test_reliability.sequential import SequentialReliabilityEstimator
from scripts import run_exp_f_001


def _flaky_estimator(n_stable: int = 16, n_flaky: int = 24) -> SequentialReliabilityEstimator:
    est = SequentialReliabilityEstimator(prior_flaky_prob=0.05, prior_strength_kappa=5.0)
    est.update_batch_counts(n_stable, n_flaky)
    return est


def _stable_estimator(n_stable: int = 30) -> SequentialReliabilityEstimator:
    est = SequentialReliabilityEstimator(prior_flaky_prob=0.0365, prior_strength_kappa=20.0)
    est.update_batch_counts(n_stable, 0)
    return est


def test_oracle_leakage_invariance_across_all_policies() -> None:
    """Changing `bug.fault_tests` while holding observable inputs fixed MUST NOT alter P0-P5 decisions."""
    candidates = (
        CandidateArchRecord("P.T0", 0.4, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
        CandidateArchRecord("P.T1", 0.5, 0.6, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
        CandidateArchRecord("P.T2", 0.3, 0.2, -1, -1, "none", covered_impacted_prod=frozenset({"C"})),
        CandidateArchRecord("P.T3", 0.3, 0.1, -1, -1, "none"),
    )
    bug_a = BugScenarioData("P", 1, candidates, frozenset({"P.T0"}))
    bug_b = BugScenarioData("P", 1, candidates, frozenset({"P.T2", "P.T3"}))

    # Fixed observable episode (identical prior_history, initial failures, reruns)
    ep = SimulatedBugEpisode(
        scenario_name="S2_adversarial_25pct_fault_flaky",
        is_simulated=True,
        q_latent={"P.T0": 0.9, "P.T1": 0.7, "P.T2": 0.99, "P.T3": 0.99},
        prior_history={
            "P.T0": (False,) * 20 + (True,) * 2,
            "P.T1": (False,) * 15 + (True,) * 5,
            "P.T2": (False,) * 25,
            "P.T3": (False,) * 25,
        },
        prior_observations={"P.T0": (20, 2), "P.T1": (15, 5), "P.T2": (25, 0), "P.T3": (25, 0)},
        initial_failed_tests=frozenset({"P.T0", "P.T1", "P.T2"}),
        true_failure_class={"P.T0": "regression_associated", "P.T1": "flaky_candidate", "P.T2": "regression_associated"},
        rerun_outcomes_table={"P.T0": (True, True), "P.T1": (False, False), "P.T2": (True, True)},
        outage_active=False,
    )

    for pname in (
        "P0_ordinary_no_reliability",
        "P1_punitive_iq_no_rerun",
        "P2_nonpunitive_flag_no_rerun",
        "P3_rerun_all_k1_capped",
        "P4_selective_rerun_calibrated",
        "P5_combined_twostage_nonpunitive",
    ):
        cfg = PolicyConfig(policy_name=pname, use_canary_probe=pname.startswith(("P4_", "P5_")))
        ma = evaluate_episode_policy(bug_a, ep, cfg, primary_budget_frac=1.0, rerun_budget_frac=0.5, seed=42)
        mb = evaluate_episode_policy(bug_b, ep, cfg, primary_budget_frac=1.0, rerun_budget_frac=0.5, seed=42)
        assert ma["ordered_tests"] == mb["ordered_tests"], pname
        assert ma["decisions"] == mb["decisions"], pname

    # Coverage absent -> static sole coverer MUST be None ("unknown"), never guessed!
    no_cov = (
        CandidateArchRecord("X.T0", 0.5, 0.9, -1, -1, "none"),
        CandidateArchRecord("X.T1", 0.5, 0.1, -1, -1, "none"),
    )
    assert compute_static_sole_coverers(no_cov) is None


def test_adversarial_fail_to_fail_on_very_flaky_test_stays_regression_and_spares_q() -> None:
    est = _flaky_estimator(n_stable=16, n_flaky=24)
    before = est.estimate()
    assert before.p_flaky_mean > 0.50

    ctx = FailureContext("com.app.FlakyRegressionTest", 0.5, True, True, before, 5, 1)
    cfg = PolicyConfig(policy_name="P4_selective_rerun_calibrated", k_max_reruns=1, use_canary_probe=False)
    dec, cost = triage_single_failure(ctx, cfg, lambda _t, _a: True, 2.0, CausalOutageState(), estimator=est)
    after = est.estimate()

    assert dec.classification == "regression_associated"
    assert dec.initial_failure_recorded is True
    assert dec.suppressed_without_alert is False
    assert dec.requires_review is True
    assert dec.sole_coverer_warning is True
    assert dec.sole_coverer_status == "sole"
    assert dec.num_reruns_executed == 1
    assert cost == pytest.approx(0.5)
    assert after.n_flaky_events == before.n_flaky_events
    assert after.n_deterministic_fail_events == before.n_deterministic_fail_events + 1
    assert after.q_reliability_mean == before.q_reliability_mean


def test_adversarial_fail_to_pass_and_sole_coverer_and_unknown_status() -> None:
    est = _flaky_estimator(n_stable=20, n_flaky=10)
    rel = est.estimate()

    # Sole coverer -> P2 MUST stay inconclusive
    dec_sole, _ = triage_single_failure(
        FailureContext("com.app.SoleCoverer", 0.3, True, True, rel, 3, 1),
        PolicyConfig(policy_name="P2_nonpunitive_flag_no_rerun"),
        lambda _t, _a: False, 0.0, CausalOutageState(),
    )
    assert dec_sole.classification == "inconclusive"
    assert dec_sole.sole_coverer_status == "sole"

    # Unknown coverage (None) -> P2 MUST stay inconclusive and report missing input!
    dec_unk, _ = triage_single_failure(
        FailureContext("com.app.UnknownCov", 0.3, False, None, rel, 3, 1),
        PolicyConfig(policy_name="P2_nonpunitive_flag_no_rerun"),
        lambda _t, _a: False, 0.0, CausalOutageState(),
    )
    assert dec_unk.classification == "inconclusive"
    assert dec_unk.sole_coverer_status == "unknown"
    assert "sole_coverer_coverage_mapping" in dec_unk.missing_inputs

    # Non-sole coverer (False) -> P2 flags flaky_candidate and P2 burst emits environment_related
    dec_ns, _ = triage_single_failure(
        FailureContext("com.app.NonSoleFlaky", 0.3, False, False, rel, 3, 1),
        PolicyConfig(policy_name="P2_nonpunitive_flag_no_rerun"),
        lambda _t, _a: False, 0.0, CausalOutageState(),
    )
    assert dec_ns.classification == "flaky_candidate"
    assert dec_ns.sole_coverer_status == "non_sole"

    dec_burst, _ = triage_single_failure(
        FailureContext("com.app.Burst victim", 0.3, False, False, rel, 4, 3),
        PolicyConfig(policy_name="P2_nonpunitive_flag_no_rerun"),
        lambda _t, _a: True, 0.0, CausalOutageState(),
    )
    assert dec_burst.classification == "environment_related"
    assert dec_burst.suspected_env_outage is True

    # P4 Fail->Pass preserves initial failure and sole_coverer_warning
    dec_p4, cost = triage_single_failure(
        FailureContext("com.app.SoleCoverer", 0.3, True, True, rel, 3, 1),
        PolicyConfig(policy_name="P4_selective_rerun_calibrated", use_canary_probe=False),
        lambda _t, _a: False, 1.0, CausalOutageState(), estimator=est,
    )
    assert dec_p4.classification == "flaky_candidate"
    assert dec_p4.initial_failure_recorded is True
    assert dec_p4.sole_coverer_warning is True
    assert cost == pytest.approx(0.3)


def test_p0_vs_p1_punitive_demotion_delays_fault_detection() -> None:
    """Flaky fault trigger ranks behind stable irrelevant test under punitive I*Q (`P1`)."""
    candidates = (
        CandidateArchRecord("T_flaky_fault", 0.5, 0.80, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
        CandidateArchRecord("T_stable_nf", 0.5, 0.50, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
    )
    bug = BugScenarioData("Syn", 1, candidates, frozenset({"T_flaky_fault"}))
    ep = SimulatedBugEpisode(
        scenario_name="S3_sole_coverer_flaky",
        is_simulated=True,
        q_latent={"T_flaky_fault": 0.4, "T_stable_nf": 0.999},
        prior_history={"T_flaky_fault": (False, True) * 15, "T_stable_nf": (False,) * 30},
        prior_observations={"T_flaky_fault": (15, 15), "T_stable_nf": (30, 0)},
        initial_failed_tests=frozenset({"T_flaky_fault"}),
        true_failure_class={"T_flaky_fault": "regression_associated"},
        rerun_outcomes_table={"T_flaky_fault": (True, True)},
        outage_active=False,
    )
    m_p0 = evaluate_episode_policy(bug, ep, PolicyConfig("P0_ordinary_no_reliability"), 0.5, 0.0, seed=42)
    m_p1 = evaluate_episode_policy(bug, ep, PolicyConfig("P1_punitive_iq_no_rerun"), 0.5, 0.0, seed=42)
    assert m_p0["ordered_tests"] == ("T_flaky_fault", "T_stable_nf")
    assert m_p1["ordered_tests"] == ("T_stable_nf", "T_flaky_fault")
    assert m_p0["fault_detection_rate"] == 1.0
    assert m_p1["missed_regression"] == 1.0
    assert m_p1["ttfd_seconds"] > m_p0["ttfd_seconds"]


def test_p3_k1_and_k2_budget_caps_and_uncapped_reference() -> None:
    rel = _flaky_estimator().estimate()
    durs = {"T0": 1.0, "T1": 1.0, "T2": 1.0}
    res_k1 = run_build_triage(
        ["T0", "T1", "T2"], durs, {"T0", "T1", "T2"}, lambda _t, _a: True,
        {k: rel for k in durs}, PolicyConfig("P3_rerun_all_k1_capped", k_max_reruns=1), 3.0, 2.0,
    )
    assert res_k1["total_cost_seconds"] <= 5.0 + 1e-9
    assert res_k1["num_reruns"] == 2
    assert res_k1["decisions"][2].classification == "inconclusive"

    res_k2_cap = run_build_triage(
        ["T0", "T1", "T2"], durs, {"T0", "T1", "T2"}, lambda _t, _a: True,
        {k: rel for k in durs}, PolicyConfig("P3_rerun_all_k2_capped", k_max_reruns=2), 3.0, 3.0,
    )
    assert res_k2_cap["total_cost_seconds"] <= 6.0 + 1e-9
    assert res_k2_cap["num_reruns"] == 3

    res_k2_uncap = run_build_triage(
        ["T0", "T1", "T2"], durs, {"T0", "T1", "T2"}, lambda _t, _a: True,
        {k: rel for k in durs}, PolicyConfig("P3_rerun_all_k2_uncapped", k_max_reruns=2, uncapped_reruns=True), 3.0, 0.0,
    )
    assert res_k2_uncap["num_reruns"] == 6
    assert res_k2_uncap["rerun_cost_seconds"] == pytest.approx(6.0)


def test_canary_multi_probe_ambiguous_budget_blocked_and_cost_attribution() -> None:
    """Tests all audited canary edge cases across multiple execution orders."""
    # 1. Single Fail->Fail canary MUST NOT confirm suite-wide outage when canary_min_probes=2!
    #    (Here FAST_NF is non-sole with narrow stable prior, so it was NOT rerun at step 1 and
    #    becomes the 1 affordable canary at step 4; ENV1..ENV3 at 1.0s exceed remaining 0.4s budget.)
    ests_1 = {k: _stable_estimator() for k in ("FAST_NF", "ENV1", "ENV2", "ENV3")}
    rel_1 = {k: v.estimate() for k, v in ests_1.items()}
    res_single = run_build_triage(
        ["FAST_NF", "ENV1", "ENV2", "ENV3"],
        {"FAST_NF": 0.1, "ENV1": 1.0, "ENV2": 1.0, "ENV3": 1.0},
        {"FAST_NF", "ENV1", "ENV2", "ENV3"},
        lambda _t, _a: True,
        rel_1,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=0.5,
        sole_coverers=set(),
        estimators=ests_1,
    )
    assert res_single["outage_confirmed"] is False
    assert res_single["outage_budget_blocked"] is True
    assert res_single["total_cost_seconds"] <= 10.5 + 1e-9
    assert ests_1["FAST_NF"].estimate().n_deterministic_fail_events == 1
    assert ests_1["FAST_NF"].estimate().n_flaky_events == 0
    # FAST_NF canary cost attributed explicitly on ENV3's decision (NOT inflated own rerun_cost_seconds!)
    dec_env3 = res_single["decisions"][3]
    assert dec_env3.used_canary_probe is True
    assert dec_env3.canary_test_names == ("FAST_NF",)
    assert dec_env3.canary_cost_seconds == pytest.approx(0.1)
    assert dec_env3.rerun_cost_seconds == pytest.approx(0.0)
    assert dec_env3.classification == "regression_associated"

    # 1a. Already-rerun sole coverer MUST NOT be re-probed as a duplicate canary!
    ests_dup = {k: _stable_estimator() for k in ("REG_FAST", "ENV1", "ENV2", "ENV3")}
    rel_dup = {k: v.estimate() for k, v in ests_dup.items()}
    res_dup = run_build_triage(
        ["REG_FAST", "ENV1", "ENV2", "ENV3"],
        {"REG_FAST": 0.1, "ENV1": 1.0, "ENV2": 1.0, "ENV3": 1.0},
        {"REG_FAST", "ENV1", "ENV2", "ENV3"},
        lambda _t, _a: True,
        rel_dup,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=0.5,
        sole_coverers={"REG_FAST"},
        estimators=ests_dup,
    )
    assert res_dup["outage_confirmed"] is False
    assert res_dup["outage_budget_blocked"] is True
    assert res_dup["canary_test_names"] == ()
    assert res_dup["decisions"][3].used_canary_probe is False
    assert ests_dup["REG_FAST"].estimate().n_deterministic_fail_events == 1

    # 1b. Reversed order (REG_FAST executes 4th, already-confirmed burst from E0/E1):
    #     static sole coverer MUST still retain regression_associated + sole_coverer_warning!
    ests_rev = {k: _stable_estimator() for k in ("E0", "E1", "E2", "REG_FAST")}
    rel_rev = {k: v.estimate() for k, v in ests_rev.items()}
    res_rev = run_build_triage(
        ["E0", "E1", "E2", "REG_FAST"],
        {"E0": 0.5, "E1": 0.5, "E2": 0.5, "REG_FAST": 0.1},
        {"E0", "E1", "E2", "REG_FAST"},
        lambda _t, _a: True,
        rel_rev,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=5.0,
        sole_coverers={"REG_FAST"},
        estimators=ests_rev,
    )
    assert res_rev["outage_confirmed"] is True
    dec_rev = {d.test_name: d for d in res_rev["decisions"]}
    assert dec_rev["REG_FAST"].classification == "regression_associated"
    assert dec_rev["REG_FAST"].sole_coverer_warning is True
    assert dec_rev["REG_FAST"].suspected_env_outage is True

    # 2. Two distinct Fail->Fail canaries confirm outage -> non-sole becomes environment_related,
    #    while a LATER sole coverer retains regression_associated!
    ests_2 = {k: _stable_estimator() for k in ("E0", "E1", "E2", "E3", "E4", "SOLE_LATE")}
    rel_2 = {k: v.estimate() for k, v in ests_2.items()}
    res_conf = run_build_triage(
        ["E0", "E1", "E2", "E3", "E4", "SOLE_LATE"],
        {k: 0.5 for k in ests_2},
        set(ests_2.keys()),
        lambda _t, _a: True,
        rel_2,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=5.0,
        sole_coverers={"SOLE_LATE"},
        estimators=ests_2,
    )
    assert res_conf["outage_confirmed"] is True
    assert len(res_conf["canary_test_names"]) == 2
    assert set(res_conf["canary_test_names"]).issubset({"E0", "E1", "E2", "E3"})  # Never future E4/SOLE_LATE!
    assert res_conf["canary_cost_seconds"] == pytest.approx(1.0)
    # Canary estimators incremented deterministic fail count, zero flaky events!
    for cname in res_conf["canary_test_names"]:
        assert ests_2[cname].estimate().n_deterministic_fail_events == 1
        assert ests_2[cname].estimate().n_flaky_events == 0
    dec_by = {d.test_name: d for d in res_conf["decisions"]}
    assert dec_by["E4"].classification == "environment_related"
    assert dec_by["E4"].suspected_env_outage is True
    assert dec_by["SOLE_LATE"].classification == "regression_associated"
    assert dec_by["SOLE_LATE"].sole_coverer_warning is True
    assert dec_by["SOLE_LATE"].suspected_env_outage is True

    # 3. Ambiguous canary (Fail->Pass) MUST NOT freeze subsequent deterministic Fail->Fail sole coverer!
    ests_3 = {k: _stable_estimator() for k in ("E0", "E1", "E2", "E3", "LATE_REG")}
    rel_3 = {k: v.estimate() for k, v in ests_3.items()}
    res_amb = run_build_triage(
        ["E0", "E1", "E2", "E3", "LATE_REG"],
        {k: 0.5 for k in ests_3},
        set(ests_3.keys()),
        lambda t, _a: t == "LATE_REG",  # Canaries flip to Pass; LATE_REG fails deterministically!
        rel_3,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=10.0,
        rerun_budget_seconds=5.0,
        sole_coverers={"LATE_REG"},
        estimators=ests_3,
    )
    assert res_amb["outage_confirmed"] is False
    assert res_amb["outage_ambiguous"] is True
    dec_amb = {d.test_name: d for d in res_amb["decisions"]}
    assert dec_amb["LATE_REG"].classification == "regression_associated"
    assert dec_amb["LATE_REG"].num_reruns_executed == 1
    assert dec_amb["LATE_REG"].suspected_env_outage is True

    # 4. Unaffordable canary (budget < duration of every candidate) -> zero spend, no freeze, consistent inconclusive
    ests_4 = {k: _stable_estimator() for k in ("A", "B", "C", "D")}
    rel_4 = {k: v.estimate() for k, v in ests_4.items()}
    res_unaff = run_build_triage(
        ["A", "B", "C", "D"],
        {k: 5.0 for k in ests_4},
        set(ests_4.keys()),
        lambda _t, _a: True,
        rel_4,
        PolicyConfig("P4_selective_rerun_calibrated", canary_min_observed_exec=4, canary_min_observed_fails=3, canary_min_probes=2),
        primary_budget_seconds=25.0,
        rerun_budget_seconds=1.0,
        sole_coverers={"D"},
        estimators=ests_4,
    )
    assert res_unaff["rerun_cost_seconds"] == pytest.approx(0.0)
    assert res_unaff["outage_confirmed"] is False
    assert res_unaff["outage_budget_blocked"] is True
    assert res_unaff["decisions"][3].classification == "inconclusive"


def test_s6_and_s7_chronological_drift_respects_decay() -> None:
    bug = BugScenarioData(
        "Syn", 1,
        (
            CandidateArchRecord("T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"B"})),
        ),
        frozenset({"T0"}),
    )
    emp = np.array([0.20])

    # S6 deterministic regression on historically flaky test stays regression_associated & spares Q(t)
    ep_s6 = simulate_bug_episode(bug, "S6_deterministic_regression_on_flaky", emp, seed=42, n_prior_builds=30)
    assert sum(ep_s6.prior_history["T0"]) == 6
    m_s6 = evaluate_episode_policy(bug, ep_s6, PolicyConfig("P4_selective_rerun_calibrated"), 1.0, 1.0, seed=42)
    assert m_s6["false_suppression_rate"] == 0.0
    assert m_s6["missed_regression"] == 0.0

    # S7 order sensitivity: reversed sequence vs chronological drift MUST differ under decay < 1.0,
    # and match identically under decay == 1.0!
    ep_late = SimulatedBugEpisode(
        scenario_name="S7_nonstationary_drift",
        is_simulated=True,
        q_latent={"T0": 0.65, "T1": 0.999},
        prior_history={"T0": (False,) * 20 + (True,) * 5 + (False,) * 5, "T1": (False,) * 30},
        prior_observations={"T0": (25, 5), "T1": (30, 0)},
        initial_failed_tests=frozenset({"T0"}),
        true_failure_class={"T0": "regression_associated"},
        rerun_outcomes_table={"T0": (True, True)},
        outage_active=False,
    )
    ep_early = SimulatedBugEpisode(
        scenario_name="S7_nonstationary_drift",
        is_simulated=True,
        q_latent=ep_late.q_latent,
        prior_history={"T0": tuple(reversed(ep_late.prior_history["T0"])), "T1": (False,) * 30},
        prior_observations=ep_late.prior_observations,
        initial_failed_tests=ep_late.initial_failed_tests,
        true_failure_class=ep_late.true_failure_class,
        rerun_outcomes_table=ep_late.rerun_outcomes_table,
        outage_active=False,
    )

    # Under decay=1.0: exact order invariance!
    e_late_1 = SequentialReliabilityEstimator(0.0365, 5.0, decay=1.0)
    e_early_1 = SequentialReliabilityEstimator(0.0365, 5.0, decay=1.0)
    for x in ep_late.prior_history["T0"]:
        e_late_1.update_flaky_observation(x)
    for x in ep_early.prior_history["T0"]:
        e_early_1.update_flaky_observation(x)
    assert e_late_1.estimate().p_flaky_mean == pytest.approx(e_early_1.estimate().p_flaky_mean)

    # Under decay=0.90: harness-level policy decision MUST reflect recency order (high recent flakiness -> rerun)!
    cfg_sel = PolicyConfig(
        "P4_selective_rerun_calibrated", rerun_p_flaky_threshold=0.10, rerun_uncertainty_threshold=0.99, use_canary_probe=False
    )
    m_late = evaluate_episode_policy(bug, ep_late, cfg_sel, 1.0, 1.0, recency_decay=0.90, seed=42)
    m_early = evaluate_episode_policy(bug, ep_early, cfg_sel, 1.0, 1.0, recency_decay=0.90, seed=42)
    # T0 is static sole coverer here -> remove cov on T0 to test threshold sensitivity cleanly
    bug_ns = BugScenarioData(
        "Syn", 1,
        (
            CandidateArchRecord("T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"A"})),
        ),
        frozenset({"T0"}),
    )
    m_late_ns = evaluate_episode_policy(bug_ns, ep_late, cfg_sel, 1.0, 1.0, recency_decay=0.90, seed=42)
    m_early_ns = evaluate_episode_policy(bug_ns, ep_early, cfg_sel, 1.0, 1.0, recency_decay=0.90, seed=42)
    assert m_late_ns["num_reruns"] == 1.0
    assert m_early_ns["num_reruns"] == 0.0
    assert m_late["false_suppression_rate"] == 0.0 and m_early["false_suppression_rate"] == 0.0


def test_lopo_exclusion_and_separate_p5_tuning() -> None:
    def _make_bug(proj: str, bid: int) -> BugScenarioData:
        return BugScenarioData(
            project=proj,
            bug_id=bid,
            candidates=(
                CandidateArchRecord(f"{proj}.T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
                CandidateArchRecord(f"{proj}.T1", 0.5, 0.2, -1, -1, "none", covered_impacted_prod=frozenset({"B"})),
                CandidateArchRecord(f"{proj}.T2", 0.5, 0.1, -1, -1, "none"),
            ),
            fault_tests=frozenset({f"{proj}.T0"}),
        )

    bugs = [_make_bug("P1", 1), _make_bug("P2", 1), _make_bug("P3_held", 1)]
    emp = np.array([0.05, 0.15, 0.25])
    ep_map = {(b.project, b.bug_id): [simulate_bug_episode(b, "S2_adversarial_25pct_fault_flaky", emp, seed=42)] for b in bugs}
    train_only = [b for b in bugs if b.project != "P3_held"]

    with pytest.raises(AssertionError):
        tune_lopo_p4_thresholds(bugs, ep_map, [0.05], [0.20], 1.0, 0.5, 5.0, 1.0, 0.0365, held_out_project="P3_held")

    thr_p4_a = tune_lopo_p4_thresholds(train_only, ep_map, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365, "P3_held")
    thr_p5_a = tune_lopo_policy_thresholds(
        train_only, ep_map, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365,
        held_out_project="P3_held", policy_name="P5_combined_twostage_nonpunitive",
    )
    ep_map_mut = dict(ep_map)
    ep_map_mut[("P3_held", 1)] = [simulate_bug_episode(bugs[2], "S5_correlated_env_outage", emp, seed=999)]
    thr_p4_b = tune_lopo_p4_thresholds(train_only, ep_map_mut, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365, "P3_held")
    thr_p5_b = tune_lopo_policy_thresholds(
        train_only, ep_map_mut, [0.02, 0.20], [0.10, 0.35], 1.0, 0.5, 5.0, 1.0, 0.0365,
        held_out_project="P3_held", policy_name="P5_combined_twostage_nonpunitive",
    )
    assert thr_p4_a == thr_p4_b
    assert thr_p5_a == thr_p5_b


def test_p5_end_to_end_and_all_explanations_and_reproducibility() -> None:
    bug = BugScenarioData(
        "Syn", 1,
        (
            CandidateArchRecord("Syn.T0", 0.4, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("Syn.T1", 0.3, 0.5, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
            CandidateArchRecord("Syn.T2", 0.2, 0.0, -1, -1, "none"),
            CandidateArchRecord("Syn.T3", 0.2, 0.0, -1, -1, "none"),
        ),
        frozenset({"Syn.T0"}),
    )
    emp = np.array([0.05, 0.20, 0.35])
    for sc in SCENARIO_NAMES:
        ep1 = simulate_bug_episode(bug, sc, emp, seed=42, n_prior_builds=15)
        ep2 = simulate_bug_episode(bug, sc, emp, seed=42, n_prior_builds=15)
        assert ep1 == ep2
        assert all(0.0 < q < 1.0 for q in ep1.q_latent.values())
        m_p5 = evaluate_episode_policy(
            bug, ep1, PolicyConfig(policy_name="P5_combined_twostage_nonpunitive"), 1.0, 0.5, seed=42
        )
        assert m_p5["total_cost_frac"] <= 1.5 + 1e-9
        tri = compute_triage_macro_metrics(m_p5["triage_pairs"])  # type: ignore[arg-type]
        assert tri["n_decisions"] >= 1
        assert "classes_present_in_macro_f1" in tri and "classes_excluded_zero_support" in tri

    # Verify explanation records for ALL 4 triage classes + ranking
    rel = _flaky_estimator().estimate()
    from ml.failure_analysis.triage import TriageDecision
    expected_snippets = {
        "flaky_candidate": "NOT confirmed benign",
        "regression_associated": "NOT definitive proof of root cause",
        "environment_related": "verify CI infrastructure health",
        "inconclusive": "Insufficient evidence or budget",
    }
    for cls_name, snippet in expected_snippets.items():
        dec = TriageDecision(
            test_name="Syn.T0", classification=cls_name, confidence=0.6,
            initial_failure_recorded=True, suppressed_without_alert=False, requires_review=True,
            num_reruns_executed=0, rerun_cost_seconds=0.0, rerun_outcomes=(),
            evidence_reasons=("test reason",), missing_inputs=(), reliability_evidence_tier=rel.evidence_tier,
            sole_coverer_status="non_sole", canary_test_name="Syn.T1" if cls_name == "environment_related" else None,
            canary_test_names=("Syn.T1",) if cls_name == "environment_related" else (),
            canary_cost_seconds=0.3 if cls_name == "environment_related" else 0.0,
            suspected_env_outage=(cls_name == "environment_related"),
        )
        expl = explain_triage_decision(dec, rel)
        assert snippet in expl.uncertainty_note
        assert expl.signal_breakdown["sole_coverer_status"] == "non_sole"
        assert "canary_cost_seconds" in expl.signal_breakdown

    rank_expl = explain_ranking_decision("Syn.T0", 1, "syntax_impact", 0.9, "syntax_direct", 0.4)
    assert "reliability_history" in rank_expl.missing_inputs


def test_runner_gate_overwrite_yaml_consumption_and_metadata(tmp_path: Path) -> None:
    # 1. Execution gate refuses without --approved-full-run (non-zero exit code)
    assert run_exp_f_001.main([]) == 2

    # 2. Overwrite protection refuses to overwrite existing output without --overwrite
    existing = tmp_path / "existing.json"
    existing.write_text('{"sentinel": true}', encoding="utf-8")
    assert run_exp_f_001.main(["--approved-full-run", "--output", str(existing)]) == 1
    assert json.loads(existing.read_text(encoding="utf-8")) == {"sentinel": True}

    # 3. Real YAML loads cleanly and matches SCENARIO_NAMES (9 entries across 8 families)
    real_cfg = yaml.safe_load((Path("experiments/configurations/exp_f_001.yaml")).read_text(encoding="utf-8"))
    assert real_cfg["scenarios"] == list(SCENARIO_NAMES)
    assert len(real_cfg["scenarios"]) == 9

    # 4. Tiny synthetic config verifies YAML consumption, Lang/non-Lang, cov tiers, sweeps & metadata
    mini_cfg = {
        "experiment_id": "EXP-F-001-UNIT",
        "seeds": [42, 43],
        "n_bootstrap": 50,
        "primary_budgets": [0.50],
        "rerun_budget_caps": [0.10],
        "n_prior_builds": 10,
        "ci_level": 0.85,
        "lopo_tuning_budget": {"primary_budget": 0.50, "rerun_budget_cap": 0.10},
        "lopo_loss_weights": {"false_suppression_rate": 10.0, "missed_regression": 5.0, "wasted_flaky_alerts": 1.0, "rerun_cost_frac": 2.0},
        "p5_separate_lopo_tuning": True,
        "fixed_parameters": real_cfg["fixed_parameters"],
        "p5_two_stage_config": real_cfg["p5_two_stage_config"],
        "uncapped_p3_references": [{"name": "P3_rerun_all_k1_uncapped", "k_max_reruns": 1}],
        "lopo_tuned_grids": {"rerun_p_flaky_threshold": [0.05], "rerun_uncertainty_threshold": [0.20]},
        "sensitivity_sweeps": {
            "enabled": True,
            "scenarios": ["S7_nonstationary_drift"],
            "budget": {"primary_budget": 0.50, "rerun_budget_cap": 0.10},
            "prior_strength_kappa": [2.0, 5.0],
            "recency_decay": [0.90, 1.0],
        },
        "scenarios": ["S0_clean_reference", "S7_nonstationary_drift"],
        "statistical_independence_note": "unit test only",
    }
    mini_bugs = [
        BugScenarioData("Lang", 1, (
            CandidateArchRecord("Lang.T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("Lang.T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"B"})),
        ), frozenset({"Lang.T0"})),
        BugScenarioData("Cli", 1, (
            CandidateArchRecord("Cli.T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"C"})),
            CandidateArchRecord("Cli.T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"D"})),
        ), frozenset({"Cli.T0"})),
    ]
    res = run_exp_f_001.run_experiment(mini_cfg, mini_bugs, np.array([0.20]), {"synthetic": True})
    meta = res["metadata"]
    assert meta["git_sha"] != ""
    assert meta["timestamp_utc"]
    assert meta["n_bugs"] == 2 and meta["n_projects"] == 2 and meta["projects"] == ["Cli", "Lang"]
    assert meta["p5_shares_p4_thresholds"] is False
    assert meta["ci_level"] == 0.85
    assert meta["lopo_tuning_budget"] == {"primary_budget": 0.50, "rerun_budget_cap": 0.10}
    assert res["sensitivity_sweeps"]["executed"] is True
    assert "primary_50_rerun_10" in res["scenarios"]["S0_clean_reference"]["budgets"]
    b_out = res["scenarios"]["S0_clean_reference"]["budgets"]["primary_50_rerun_10"]
    p4_out = b_out["policies"]["P4_selective_rerun_calibrated"]
    assert p4_out["lang_only"] and p4_out["non_lang"]
    assert p4_out["q_latent_cov_by_tier"]
    assert set(p4_out["triage_quality_per_project"].keys()) == {"Cli", "Lang"}
    assert "ttfd_seconds" in p4_out["seed_distribution_iqr"]
    assert set(b_out["paired_p4_holm_by_metric"].keys()) == set(run_exp_f_001.PAIRED_METRIC_FAMILIES)
    assert "P3_rerun_all_k1_uncapped" in res["scenarios"]["S0_clean_reference"]["uncapped_references"]["primary_50"]


def test_eval_cache_equivalence_and_isolation() -> None:
    bug = BugScenarioData(
        "Lang", 7,
        (
            CandidateArchRecord("Lang.T0", 0.4, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("Lang.T1", 0.3, 0.5, 2, 2, "syntax_direct", covered_impacted_prod=frozenset({"B"})),
            CandidateArchRecord("Lang.T2", 0.2, 0.2, -1, -1, "none", covered_impacted_prod=frozenset({"B"})),
        ),
        frozenset({"Lang.T0"}),
    )
    ep = simulate_bug_episode(bug, "S7_nonstationary_drift", np.array([0.15, 0.30]), seed=42, n_prior_builds=15)
    cache = EvalCache()

    # Mutating cloned estimator & static durations returned by cache MUST NOT corrupt future hits
    est_a, snap_a, key_a = cache.get_prior_test_state("Lang.T0", ep.prior_history["Lang.T0"], 5.0, 0.90, 0.0365, 0.90)
    est_a.update_flaky_observation(True)
    est_a.update_duration(99.0)
    est_b, snap_b, key_b = cache.get_prior_test_state("Lang.T0", ep.prior_history["Lang.T0"], 5.0, 0.90, 0.0365, 0.90)
    assert snap_b == snap_a and key_b == key_a and est_b.posterior_key() == key_a

    durs_a, _, _, _ = cache.get_static_meta(bug.candidates)
    durs_a["Lang.T0"] = 9999.0
    durs_b, _, _, _ = cache.get_static_meta(bug.candidates)
    assert durs_b["Lang.T0"] == pytest.approx(0.4)

    # Cached == uncached across ALL policies and multiple evaluation orders
    pols = list(run_exp_f_001.CAPPED_POLICIES)
    res_unc = {}
    res_fwd = {}
    res_rev = {}
    for pname in pols:
        pcfg = PolicyConfig(pname, use_canary_probe=pname.startswith(("P4_", "P5_")))
        res_unc[pname] = evaluate_episode_policy(bug, ep, pcfg, 1.0, 0.5, recency_decay=0.90, seed=42, eval_cache=None)
        res_fwd[pname] = evaluate_episode_policy(bug, ep, pcfg, 1.0, 0.5, recency_decay=0.90, seed=42, eval_cache=cache)
    for pname in reversed(pols):
        pcfg = PolicyConfig(pname, use_canary_probe=pname.startswith(("P4_", "P5_")))
        res_rev[pname] = evaluate_episode_policy(bug, ep, pcfg, 1.0, 0.5, recency_decay=0.90, seed=42, eval_cache=cache)
    for pname in pols:
        assert res_fwd[pname] == res_unc[pname]
        assert res_rev[pname] == res_unc[pname]


def test_checkpoint_resume_incompatible_rejection_and_atomic_write_safety(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real_cfg = yaml.safe_load((Path("experiments/configurations/exp_f_001.yaml")).read_text(encoding="utf-8"))
    mini_cfg = {
        "experiment_id": "EXP-F-001-CKPT-TEST",
        "seeds": [42, 43],
        "n_bootstrap": 30,
        "primary_budgets": [0.50],
        "rerun_budget_caps": [0.10],
        "n_prior_builds": 10,
        "ci_level": 0.90,
        "lopo_tuning_budget": {"primary_budget": 0.50, "rerun_budget_cap": 0.10},
        "lopo_loss_weights": real_cfg["lopo_loss_weights"],
        "p5_separate_lopo_tuning": True,
        "fixed_parameters": real_cfg["fixed_parameters"],
        "p5_two_stage_config": real_cfg["p5_two_stage_config"],
        "uncapped_p3_references": [{"name": "P3_rerun_all_k1_uncapped", "k_max_reruns": 1}],
        "lopo_tuned_grids": {"rerun_p_flaky_threshold": [0.05], "rerun_uncertainty_threshold": [0.20]},
        "sensitivity_sweeps": {
            "enabled": True,
            "scenarios": ["S7_nonstationary_drift"],
            "budget": {"primary_budget": 0.50, "rerun_budget_cap": 0.10},
            "prior_strength_kappa": [5.0],
            "recency_decay": [0.90, 1.0],
        },
        "scenarios": ["S0_clean_reference", "S7_nonstationary_drift"],
        "statistical_independence_note": "unit test only",
    }
    bugs = [
        BugScenarioData("Lang", 1, (
            CandidateArchRecord("Lang.T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"A"})),
            CandidateArchRecord("Lang.T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"B"})),
        ), frozenset({"Lang.T0"})),
        BugScenarioData("Cli", 1, (
            CandidateArchRecord("Cli.T0", 0.5, 0.9, 1, 1, "syntax_direct", covered_impacted_prod=frozenset({"C"})),
            CandidateArchRecord("Cli.T1", 0.5, 0.1, -1, -1, "none", covered_impacted_prod=frozenset({"D"})),
        ), frozenset({"Cli.T0"})),
    ]
    emp = np.array([0.20])
    ds_meta = {"synthetic_hash": "abc123"}

    # 1. Full uncached reference
    ref = run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, eval_use_cache=False, git_sha_override="sha_test")

    # 2. Simulate interruption during scenario 2 (after scenario 1 checkpoint committed!)
    ckpt_dir = tmp_path / "ckpts"
    real_run_one = run_exp_f_001._run_one_scenario
    calls = {"n": 0}

    def _fail_on_second(sc, *args, **kwargs):
        calls["n"] += 1
        if sc == "S7_nonstationary_drift":
            raise RuntimeError("simulated crash mid-scenario-2")
        return real_run_one(sc, *args, **kwargs)

    monkeypatch.setattr(run_exp_f_001, "_run_one_scenario", _fail_on_second)
    with pytest.raises(RuntimeError, match="simulated crash"):
        run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, checkpoint_dir=ckpt_dir, resume=False, git_sha_override="sha_test")

    # Verify S0 checkpoint preserved and fresh non-resume refuses to clobber it
    assert (ckpt_dir / "manifest.json").is_file()
    assert (ckpt_dir / "scenario_S0_clean_reference.json").is_file()
    assert not (ckpt_dir / "scenario_S7_nonstationary_drift.json").exists()
    with pytest.raises(FileExistsError):
        run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, checkpoint_dir=ckpt_dir, resume=False, git_sha_override="sha_test")

    # 3. Restore & resume -> skips S0, finishes S7 + sweeps, matches uncached reference EXACTLY!
    monkeypatch.setattr(run_exp_f_001, "_run_one_scenario", real_run_one)
    resumed = run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, checkpoint_dir=ckpt_dir, resume=True, git_sha_override="sha_test")
    assert resumed["run_status"] == "complete"
    ref_cmp = dict(ref)
    res_cmp = dict(resumed)
    ref_meta = dict(ref_cmp.pop("metadata"))
    res_meta = dict(res_cmp.pop("metadata"))
    ref_meta.pop("timestamp_utc")
    res_meta.pop("timestamp_utc")
    assert res_meta == ref_meta
    assert json.dumps(res_cmp, sort_keys=True) == json.dumps(ref_cmp, sort_keys=True)

    # 4. Incompatible config, dataset hash, git SHA, schema version, and corrupted partial checkpoint MUST fail
    bad_cfg = dict(mini_cfg, n_bootstrap=31)
    with pytest.raises(ValueError, match="config_sha256"):
        run_exp_f_001.run_experiment(bad_cfg, bugs, emp, ds_meta, checkpoint_dir=ckpt_dir, resume=True, git_sha_override="sha_test")
    with pytest.raises(ValueError, match="dataset_metadata_sha256"):
        run_exp_f_001.run_experiment(mini_cfg, bugs, emp, {"synthetic_hash": "CHANGED"}, checkpoint_dir=ckpt_dir, resume=True, git_sha_override="sha_test")
    with pytest.raises(ValueError, match="git_sha"):
        run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, checkpoint_dir=ckpt_dir, resume=True, git_sha_override="sha_other")

    bad_s0 = tmp_path / "ckpts_partial"
    bad_s0.mkdir()
    (bad_s0 / "manifest.json").write_text((ckpt_dir / "manifest.json").read_text(encoding="utf-8"), encoding="utf-8")
    p_s0 = json.loads((ckpt_dir / "scenario_S0_clean_reference.json").read_text(encoding="utf-8"))
    p_s0["status"] = "partial"
    (bad_s0 / "scenario_S0_clean_reference.json").write_text(json.dumps(p_s0), encoding="utf-8")
    with pytest.raises(ValueError, match="partial"):
        run_exp_f_001.run_experiment(mini_cfg, bugs, emp, ds_meta, checkpoint_dir=bad_s0, resume=True, git_sha_override="sha_test")

    # 5. Atomic write failure MUST preserve existing valid file and remove temp file
    target = tmp_path / "safe.json"
    run_exp_f_001._atomic_write_json(target, {"ok": 1})

    def _boom(_src, _dst):
        raise OSError("simulated disk error on replace")

    monkeypatch.setattr(run_exp_f_001.os, "replace", _boom)
    with pytest.raises(OSError, match="simulated disk error"):
        run_exp_f_001._atomic_write_json(target, {"ok": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"ok": 1}
    assert list(tmp_path.glob("*.tmp")) == []
