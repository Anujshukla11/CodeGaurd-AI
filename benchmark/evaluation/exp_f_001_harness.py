"""Reproducible scenario simulator, LOPO tuner, and metric harness for `EXP-F-001` (`T-023`).

Marked strictly `[SIMULATED JOINT]` (`is_simulated=True`).
Enforces:
- Known interior latent reliability `q_latent ∈ (0, 1)` (NEVER exact `1.0` point mass!).
- Strict Leave-One-Project-Out (LOPO) threshold tuning: zero held-out project leakage.
- Identical total execution & rerun budget accounting across all policies.
- Per-project, 5-project macro, `Lang` vs non-`Lang`, and Monte Carlo seed distributions
  (NEVER misrepresenting `20 seeds × 141 bugs = 2,820` as independent observations!).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np

from ml.common.metrics import adaptive_expected_calibration_error, safe_log_loss
from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats
from ml.failure_analysis.triage import PolicyConfig, VALID_CLASSES, run_build_triage
from ml.test_ranking.two_stage import CandidateArchRecord, rank_two_stage
from ml.test_reliability.sequential import SequentialReliabilityEstimator

SCENARIO_NAMES = (
    "S0_clean_reference",
    "S1_uniform_overlap_5pct",
    "S1_uniform_overlap_10pct",
    "S2_adversarial_25pct_fault_flaky",
    "S3_sole_coverer_flaky",
    "S4_cold_start_unseen",
    "S5_correlated_env_outage",
    "S6_deterministic_regression_on_flaky",
    "S7_nonstationary_drift",
)


@dataclass(frozen=True)
class BugScenarioData:
    """One bug instance paired with real candidate records and fault triggers."""

    project: str
    bug_id: int
    candidates: tuple[CandidateArchRecord, ...]
    fault_tests: frozenset[str]


@dataclass(frozen=True)
class SimulatedBugEpisode:
    """Controlled `[SIMULATED JOINT]` latent truth + prior builds + current-build outcomes."""

    scenario_name: str
    is_simulated: bool
    q_latent: dict[str, float]  # STRICTLY interior in (0, 1)
    prior_observations: dict[str, tuple[int, int]]  # (n_stable, n_flaky) from builds t < current
    initial_failed_tests: frozenset[str]
    true_failure_class: dict[str, str]
    rerun_outcomes_table: dict[str, tuple[bool, ...]]  # pre-drawn deterministic-by-seed reruns
    outage_active: bool


def _draw_interior_stable_q(rng: np.random.Generator) -> float:
    return float(rng.uniform(0.995, 0.9999))


def _draw_flaky_p(rng: np.random.Generator, emp_rates: np.ndarray, low: float = 0.001, high: float = 0.99) -> float:
    val = float(rng.choice(emp_rates))
    return min(max(val, low), high)


def simulate_bug_episode(
    bug: BugScenarioData,
    scenario_name: str,
    empirical_nonzero_fail_rates: np.ndarray,
    seed: int,
    n_prior_builds: int = 30,
    k_pre_draw_reruns: int = 2,
) -> SimulatedBugEpisode:
    """Generate one reproducible `[SIMULATED JOINT]` episode with known interior `q_latent`."""
    if scenario_name not in SCENARIO_NAMES:
        raise ValueError(f"Unknown scenario_name: '{scenario_name}'")
    rng = np.random.default_rng(seed)
    test_names = [c.test_name for c in bug.candidates]
    faults = set(bug.fault_tests)
    non_faults = [t for t in test_names if t not in faults]

    suite_rate = 0.05 if scenario_name == "S1_uniform_overlap_5pct" else 0.10
    flaky_set: set[str] = set()
    p_flaky_latent: dict[str, float] = {}

    if scenario_name == "S0_clean_reference":
        k_nf = max(1, int(round(len(non_faults) * suite_rate))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
    elif scenario_name in ("S1_uniform_overlap_5pct", "S1_uniform_overlap_10pct"):
        k_all = max(1, int(round(len(test_names) * suite_rate))) if test_names else 0
        if k_all:
            flaky_set.update(rng.choice(test_names, size=min(k_all, len(test_names)), replace=False).tolist())
    elif scenario_name in ("S2_adversarial_25pct_fault_flaky", "S4_cold_start_unseen"):
        k_nf = max(1, int(round(len(non_faults) * 0.10))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
        if faults:
            f_list = sorted(faults)
            k_f = max(1, int(math.ceil(0.25 * len(f_list))))
            flaky_set.update(rng.choice(f_list, size=min(k_f, len(f_list)), replace=False).tolist())
    elif scenario_name == "S3_sole_coverer_flaky":
        k_nf = max(1, int(round(len(non_faults) * 0.10))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
        # Force ALL triggers (incl. sole coverers) to be flaky with elevated p_flaky in [0.15, 0.50]
        for ft in faults:
            flaky_set.add(ft)
            p_flaky_latent[ft] = float(rng.uniform(0.15, 0.50))
    elif scenario_name == "S6_deterministic_regression_on_flaky":
        k_nf = max(1, int(round(len(non_faults) * 0.10))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
        for ft in faults:
            flaky_set.add(ft)
            p_flaky_latent[ft] = 0.25
    elif scenario_name == "S5_correlated_env_outage":
        k_nf = max(1, int(round(len(non_faults) * 0.10))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
    elif scenario_name == "S7_nonstationary_drift":
        k_nf = max(1, int(round(len(non_faults) * 0.10))) if non_faults else 0
        if k_nf:
            flaky_set.update(rng.choice(non_faults, size=min(k_nf, len(non_faults)), replace=False).tolist())
        for ft in faults:
            flaky_set.add(ft)
            # Final drifted latent rate is 0.35 after starting stable at 0.02
            p_flaky_latent[ft] = 0.35

    q_latent: dict[str, float] = {}
    prior_obs: dict[str, tuple[int, int]] = {}
    for t in test_names:
        if t in p_flaky_latent:
            pf = p_flaky_latent[t]
        elif t in flaky_set:
            pf = _draw_flaky_p(rng, empirical_nonzero_fail_rates)
        else:
            pf = 1.0 - _draw_interior_stable_q(rng)
        pf = min(max(pf, 1e-4), 1.0 - 1e-4)
        q_latent[t] = 1.0 - pf

        if scenario_name == "S4_cold_start_unseen":
            # Cold start: 0 to 5 prior builds
            n_b = int(rng.integers(0, 6))
            n_f = int(rng.binomial(n_b, pf)) if n_b > 0 else 0
            prior_obs[t] = (n_b - n_f, n_f)
        elif scenario_name == "S7_nonstationary_drift" and t in faults:
            # First 20 builds at 0.02, last 10 builds drifted to 0.35
            f1 = int(rng.binomial(20, 0.02))
            f2 = int(rng.binomial(10, 0.35))
            prior_obs[t] = (30 - (f1 + f2), f1 + f2)
        elif scenario_name == "S6_deterministic_regression_on_flaky" and t in faults:
            # Explicit flaky history (30 builds, 6 flips = 20%)
            prior_obs[t] = (24, 6)
        else:
            n_f = int(rng.binomial(n_prior_builds, pf))
            prior_obs[t] = (n_prior_builds - n_f, n_f)

    # Current-build initial failures & rerun outcomes
    initial_failed: set[str] = set()
    true_cls: dict[str, str] = {}
    rerun_table: dict[str, tuple[bool, ...]] = {}
    outage_active = scenario_name == "S5_correlated_env_outage"

    env_victims: set[str] = set()
    if outage_active and non_faults:
        frac = float(rng.uniform(0.30, 0.50))
        k_env = max(3, int(round(len(test_names) * frac)))
        env_victims = set(rng.choice(non_faults, size=min(k_env, len(non_faults)), replace=False).tolist())

    for t in test_names:
        pf = 1.0 - q_latent[t]
        if t in faults:
            initial_failed.add(t)
            true_cls[t] = "regression_associated"
            if scenario_name == "S6_deterministic_regression_on_flaky":
                # Deterministic regression -> Fail -> Fail guaranteed on both reruns!
                rerun_table[t] = tuple([True] * k_pre_draw_reruns)
            elif t in flaky_set and scenario_name in (
                "S2_adversarial_25pct_fault_flaky",
                "S3_sole_coverer_flaky",
                "S4_cold_start_unseen",
                "S7_nonstationary_drift",
            ):
                # Adversarial intermittent regression: small chance of passing on rerun (1 - pf) vs deterministic fail!
                # Wait: model 70% deterministic regression / 30% intermittent-hiding bug on flaky triggers in S2/S3
                # so both Fail->Fail and Fail->Pass risk are genuinely stress-tested!
                intermittent = bool(rng.random() < 0.30)
                if intermittent:
                    rerun_table[t] = tuple(bool(rng.random() < pf) for _ in range(k_pre_draw_reruns))
                else:
                    rerun_table[t] = tuple([True] * k_pre_draw_reruns)
            else:
                rerun_table[t] = tuple([True] * k_pre_draw_reruns)
        elif t in env_victims:
            initial_failed.add(t)
            true_cls[t] = "environment_related"
            # Correlated persistent infrastructure outage fails on canary probe too!
            rerun_table[t] = tuple([True] * k_pre_draw_reruns)
        elif t in flaky_set:
            if bool(rng.random() < pf):
                initial_failed.add(t)
                true_cls[t] = "flaky_candidate"
                # Flaky non-fault fails rarely on rerun (fails w/ prob pf, otherwise flips to Pass!)
                rerun_table[t] = tuple(bool(rng.random() < pf) for _ in range(k_pre_draw_reruns))

    return SimulatedBugEpisode(
        scenario_name=scenario_name,
        is_simulated=True,
        q_latent=q_latent,
        prior_observations=prior_obs,
        initial_failed_tests=frozenset(initial_failed),
        true_failure_class=true_cls,
        rerun_outcomes_table=rerun_table,
        outage_active=outage_active,
    )


def _rank_for_policy(
    bug: BugScenarioData,
    policy_name: str,
    rel_estimates: dict[str, float],
    seed: int,
) -> list[str]:
    recs = bug.candidates
    if policy_name == "P1_punitive_iq_no_rerun":
        return [
            r.test_name
            for r in sorted(
                recs,
                key=lambda r: (
                    -(r.static_relevance * rel_estimates[r.test_name] / (1.0 + math.log1p(max(r.duration_seconds, 0.0)))),
                    r.duration_seconds,
                    r.test_name,
                ),
            )
        ]
    if policy_name == "P5_combined_twostage_nonpunitive":
        return [
            d.test_name
            for d in rank_two_stage(
                recs,
                max_hops=2,
                include_inferred=True,
                coverage_mode="tiered_after_mirror",
                stage2_mode="diverse_within_tier",
                tie_break="duration",
                seed=seed,
            )
        ]
    # P0, P2, P3, P4 preserve strong flat_dampened_v21 order (NO punitive demotion!)
    return [
        r.test_name
        for r in sorted(
            recs,
            key=lambda r: (
                -(r.static_relevance / (1.0 + math.log1p(max(r.duration_seconds, 0.0)))),
                r.duration_seconds,
                r.test_name,
            ),
        )
    ]


def evaluate_episode_policy(
    bug: BugScenarioData,
    episode: SimulatedBugEpisode,
    cfg: PolicyConfig,
    primary_budget_frac: float,
    rerun_budget_frac: float,
    prior_strength_kappa: float = 5.0,
    recency_decay: float = 1.0,
    global_prior_flaky_rate: float = 0.0365,
    ci_level: float = 0.90,
    seed: int = 42,
) -> dict[str, object]:
    """Run one policy causally on one simulated episode and return exact metrics."""
    durations = {c.test_name: max(c.duration_seconds, 1e-3) for c in bug.candidates}
    suite_dur = sum(durations.values())
    primary_cap = suite_dur * primary_budget_frac
    rerun_cap = suite_dur * rerun_budget_frac

    estimators: dict[str, SequentialReliabilityEstimator] = {}
    rel_map = {}
    q_mean_map: dict[str, float] = {}
    for c in bug.candidates:
        est = SequentialReliabilityEstimator(
            prior_flaky_prob=global_prior_flaky_rate,
            prior_strength_kappa=prior_strength_kappa,
            decay=recency_decay,
            ci_level=ci_level,
        )
        n_s, n_f = episode.prior_observations[c.test_name]
        if n_s > 0 or n_f > 0:
            est.update_batch_counts(n_s, n_f)
        snap = est.estimate()
        estimators[c.test_name] = est
        rel_map[c.test_name] = snap
        q_mean_map[c.test_name] = snap.q_reliability_mean

    ordered = _rank_for_policy(bug, cfg.policy_name, q_mean_map, seed=seed)
    changed_coverers = {c.test_name for c in bug.candidates if c.static_relevance > 0.0}
    # Sole coverer: single trigger test or single coverer of changed code
    sole_coverers = set(bug.fault_tests) if len(bug.fault_tests) == 1 else set()

    def _rerun_fn(tname: str, attempt: int) -> bool:
        seq = episode.rerun_outcomes_table.get(tname, ())
        if not seq:
            return False
        idx = min(max(attempt - 1, 0), len(seq) - 1)
        return bool(seq[idx])

    res = run_build_triage(
        ordered_tests=ordered,
        durations=durations,
        initial_failed_tests=set(episode.initial_failed_tests),
        rerun_fn=_rerun_fn,
        reliability_by_test=rel_map,
        cfg=cfg,
        primary_budget_seconds=primary_cap,
        rerun_budget_seconds=rerun_cap,
        changed_coverers=changed_coverers,
        sole_coverers=sole_coverers,
        estimators=estimators,
    )

    decisions = res["decisions"]
    dec_by_test = {d.test_name: d for d in decisions}
    faults = set(bug.fault_tests)

    # Metrics
    surfaced_regs = [
        ft for ft in faults
        if ft in dec_by_test and dec_by_test[ft].classification in ("regression_associated", "inconclusive")
    ]
    false_suppressed = [
        ft for ft in faults
        if ft in dec_by_test and dec_by_test[ft].classification == "flaky_candidate"
    ]
    missed_regression = 1.0 if len(surfaced_regs) == 0 else 0.0
    detection_rate = len(surfaced_regs) / max(len(faults), 1)
    false_suppression_rate = len(false_suppressed) / max(len(faults), 1)

    # False regression alerts before first surfaced true regression (or across executed failures)
    wasted_flaky = 0
    for d in decisions:
        if d.test_name in faults and d.classification in ("regression_associated", "inconclusive"):
            break
        if d.test_name not in faults and d.classification == "regression_associated":
            wasted_flaky += 1

    # Time to first detection (primary + rerun seconds spent up to surfaced regression)
    ttfd: float | None = None
    elapsed_p = 0.0
    elapsed_r = 0.0
    for tname in res["executed_tests"]:
        elapsed_p += durations[tname]
        if tname in dec_by_test:
            elapsed_r += dec_by_test[tname].rerun_cost_seconds
            if tname in faults and dec_by_test[tname].classification == "regression_associated":
                ttfd = elapsed_p + elapsed_r
                break

    # Posterior coverage strictly against KNOWN interior q_latent ∈ (0, 1)
    cov_by_tier: dict[str, list[float]] = {}
    for c in bug.candidates:
        post = estimators[c.test_name].estimate()
        ql = episode.q_latent[c.test_name]
        hit = 1.0 if (post.q_ci_low <= ql <= post.q_ci_high) else 0.0
        cov_by_tier.setdefault(post.evidence_tier, []).append(hit)

    # Failure confusion tuples for 4-way Macro-F1 & calibration
    triage_pairs = [
        (
            episode.true_failure_class.get(d.test_name, "inconclusive"),
            d.classification,
            d.confidence,
        )
        for d in decisions
    ]

    return {
        "fault_detection_rate": float(detection_rate),
        "ttfd_seconds": ttfd if ttfd is not None else float(suite_dur),
        "ttfd_found": 1.0 if ttfd is not None else 0.0,
        "wasted_flaky_alerts": float(wasted_flaky),
        "false_suppression_rate": float(false_suppression_rate),
        "missed_regression": float(missed_regression),
        "num_reruns": float(res["num_reruns"]),
        "primary_cost_seconds": float(res["primary_cost_seconds"]),
        "rerun_cost_seconds": float(res["rerun_cost_seconds"]),
        "total_cost_seconds": float(res["total_cost_seconds"]),
        "rerun_cost_frac": float(res["rerun_cost_seconds"] / max(suite_dur, 1e-9)),
        "total_cost_frac": float(res["total_cost_seconds"] / max(suite_dur, 1e-9)),
        "triage_pairs": triage_pairs,
        "q_latent_cov_by_tier": {k: float(np.mean(v)) for k, v in cov_by_tier.items()},
    }


def tune_lopo_p4_thresholds(
    train_bugs: Sequence[BugScenarioData],
    train_episodes_by_bug: dict[tuple[str, int], list[SimulatedBugEpisode]],
    p_flaky_grid: Sequence[float],
    uncertainty_grid: Sequence[float],
    primary_budget_frac: float,
    rerun_budget_frac: float,
    prior_strength_kappa: float,
    recency_decay: float,
    global_prior_flaky_rate: float,
    held_out_project: str,
) -> tuple[float, float]:
    """Select `(p_flaky_thr, uncertainty_thr)` strictly on non-held-out projects!

    Objective minimizes `(10 * false_suppression + 5 * missed_reg + wasted_flaky + 2 * rerun_cost_frac)`
    purely on `train_bugs` — asserts zero overlap with `held_out_project`.
    """
    for b in train_bugs:
        if b.project == held_out_project:
            raise AssertionError(f"LOPO leakage detected: held-out project '{held_out_project}' in train_bugs!")

    best_score = float("inf")
    best_pair = (float(p_flaky_grid[0]), float(uncertainty_grid[0]))
    for p_thr in p_flaky_grid:
        for u_thr in uncertainty_grid:
            cfg = PolicyConfig(
                policy_name="P4_selective_rerun_calibrated",
                rerun_p_flaky_threshold=float(p_thr),
                rerun_uncertainty_threshold=float(u_thr),
            )
            losses: list[float] = []
            for b in train_bugs:
                for ep in train_episodes_by_bug[(b.project, b.bug_id)]:
                    m = evaluate_episode_policy(
                        bug=b,
                        episode=ep,
                        cfg=cfg,
                        primary_budget_frac=primary_budget_frac,
                        rerun_budget_frac=rerun_budget_frac,
                        prior_strength_kappa=prior_strength_kappa,
                        recency_decay=recency_decay,
                        global_prior_flaky_rate=global_prior_flaky_rate,
                    )
                    loss = (
                        10.0 * float(m["false_suppression_rate"])
                        + 5.0 * float(m["missed_regression"])
                        + float(m["wasted_flaky_alerts"])
                        + 2.0 * float(m["rerun_cost_frac"])
                    )
                    losses.append(loss)
            mean_loss = float(np.mean(losses)) if losses else float("inf")
            if mean_loss < best_score:
                best_score = mean_loss
                best_pair = (float(p_thr), float(u_thr))
    return best_pair


def compute_triage_macro_metrics(
    all_pairs: Sequence[tuple[str, str, float]],
) -> dict[str, object]:
    """Compute 4-way Macro-F1, confusion matrix, and correctness calibration metrics."""
    if not all_pairs:
        return {
            "n_decisions": 0,
            "macro_f1": float("nan"),
            "confusion_matrix": {},
            "correctness_brier": float("nan"),
            "correctness_log_loss": float("nan"),
            "correctness_adaptive_ece": float("nan"),
        }
    idx_map = {c: i for i, c in enumerate(VALID_CLASSES)}
    cm = np.zeros((len(VALID_CLASSES), len(VALID_CLASSES)), dtype=int)
    corr_y: list[int] = []
    corr_p: list[float] = []
    for y_t, y_p, conf in all_pairs:
        if y_t in idx_map and y_p in idx_map:
            cm[idx_map[y_t], idx_map[y_p]] += 1
        corr_y.append(1 if y_t == y_p else 0)
        corr_p.append(min(max(float(conf), 0.0), 1.0))

    f1s: list[float] = []
    for i in range(len(VALID_CLASSES)):
        tp = cm[i, i]
        fp = cm[:, i].sum() - tp
        fn = cm[i, :].sum() - tp
        denom = 2 * tp + fp + fn
        if denom > 0:
            f1s.append(float(2 * tp / denom))

    y_arr = np.asarray(corr_y, dtype=int)
    p_arr = np.asarray(corr_p, dtype=float)
    return {
        "n_decisions": len(all_pairs),
        "macro_f1": float(np.mean(f1s)) if f1s else float("nan"),
        "confusion_matrix": {
            VALID_CLASSES[r]: {VALID_CLASSES[c]: int(cm[r, c]) for c in range(len(VALID_CLASSES))}
            for r in range(len(VALID_CLASSES))
        },
        "correctness_brier": float(np.mean((p_arr - y_arr) ** 2)),
        "correctness_log_loss": safe_log_loss(y_arr, p_arr),
        "correctness_adaptive_ece": adaptive_expected_calibration_error(y_arr, p_arr, n_bins=10),
    }


def paired_policy_summary(
    per_bug_metrics_a: Sequence[float],
    per_bug_metrics_b: Sequence[float],
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, object]:
    """Paired bug-level summary (per-bug seed averages — never 2,820 independent pts!)."""
    return paired_comparison_stats(
        per_bug_metrics_a, per_bug_metrics_b, n_boot=n_boot, seed=seed, resample_unit="bug_instance_seed_mean"
    )


def adjust_family_p_values(p_vals: list[float | None]) -> list[float | None]:
    return holm_bonferroni_adjust(p_vals)
