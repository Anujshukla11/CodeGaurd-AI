"""Reproducible scenario simulator, LOPO tuner, and metric harness for `EXP-F-001` (`T-023`).

Marked strictly `[SIMULATED JOINT]` (`is_simulated=True`).
Enforces:
- Zero oracle leakage: `bug.fault_tests` is used ONLY for simulation truth generation
  and post-hoc metric evaluation — NEVER passed to ranking or triage policies!
- `sole_coverers` derived strictly from pre-execution `covered_impacted_prod` mappings
  (`None` / `"unknown"` when coverage data is unavailable — never guessed!).
- Ordered chronological `prior_history` sequences (`oldest -> newest`) so `recency_decay < 1.0`
  is evaluated against true temporal drift (`S7`), while `decay == 1.0` stays order-independent.
- Known interior latent reliability `q_latent ∈ (0, 1)` (NEVER exact `1.0` point mass!).
- Strict Leave-One-Project-Out (LOPO) threshold tuning: zero held-out project leakage;
  `P4` and `P5` are tuned separately on their own execution orders.
- Identical total execution & rerun budget accounting across all capped policies.
- Per-project, 5-project macro, `Lang` vs non-`Lang`, and Monte Carlo seed distributions
  (NEVER misrepresenting `20 seeds × 141 bugs = 2,820` as independent observations!).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence

import numpy as np

from ml.common.metrics import adaptive_expected_calibration_error, safe_log_loss
from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats
from ml.failure_analysis.triage import PolicyConfig, VALID_CLASSES, run_build_triage
from ml.test_ranking.two_stage import CandidateArchRecord, rank_two_stage
from ml.test_reliability.sequential import ReliabilityEstimate, SequentialReliabilityEstimator


class EvalCache:
    """Explicit, non-global cache of strictly immutable pre-execution artifacts & estimator prototypes.

    Isolation invariants:
    - Every key includes ALL parameters affecting the cached output.
    - Never returns a cached mutable `SequentialReliabilityEstimator`; callers receive `.clone()`.
    - `ReliabilityEstimate` is a frozen dataclass; `ordered_tests` is a `tuple`; coverer sets are `frozenset`.
    """

    def __init__(self) -> None:
        self._prior_by_test: dict[
            tuple[str, tuple[bool, ...], float, float, float, float],
            tuple[SequentialReliabilityEstimator, ReliabilityEstimate, tuple[float, float, float, int, int, int]],
        ] = {}
        self._static_meta: dict[
            tuple[CandidateArchRecord, ...],
            tuple[dict[str, float], float, frozenset[str], frozenset[str] | None],
        ] = {}
        self._orders: dict[tuple[object, ...], tuple[str, ...]] = {}

    def get_static_meta(
        self, candidates: tuple[CandidateArchRecord, ...]
    ) -> tuple[dict[str, float], float, frozenset[str], frozenset[str] | None]:
        cached = self._static_meta.get(candidates)
        if cached is not None:
            durations_ro, suite_dur, changed_coverers, sole_coverers = cached
            return dict(durations_ro), suite_dur, changed_coverers, sole_coverers
        durations = {c.test_name: max(c.duration_seconds, 1e-3) for c in candidates}
        suite_dur = sum(durations.values())
        changed_coverers = frozenset(c.test_name for c in candidates if c.static_relevance > 0.0)
        sole_raw = compute_static_sole_coverers(candidates)
        sole_coverers = frozenset(sole_raw) if sole_raw is not None else None
        self._static_meta[candidates] = (dict(durations), suite_dur, changed_coverers, sole_coverers)
        return durations, suite_dur, changed_coverers, sole_coverers

    def get_prior_test_state(
        self,
        test_name: str,
        history: tuple[bool, ...],
        prior_strength_kappa: float,
        recency_decay: float,
        global_prior_flaky_rate: float,
        ci_level: float,
    ) -> tuple[SequentialReliabilityEstimator, ReliabilityEstimate, tuple[float, float, float, int, int, int]]:
        key = (test_name, history, prior_strength_kappa, recency_decay, global_prior_flaky_rate, ci_level)
        cached = self._prior_by_test.get(key)
        if cached is not None:
            proto, snap, pkey = cached
            return proto.clone(), snap, pkey
        est = SequentialReliabilityEstimator(
            prior_flaky_prob=global_prior_flaky_rate,
            prior_strength_kappa=prior_strength_kappa,
            decay=recency_decay,
            ci_level=ci_level,
        )
        for is_flaky_obs in history:
            est.update_flaky_observation(bool(is_flaky_obs))
        snap = est.estimate()
        pkey = est.posterior_key()
        self._prior_by_test[key] = (est.clone(), snap, pkey)
        return est, snap, pkey

    def get_ordered_tests(
        self,
        candidates: tuple[CandidateArchRecord, ...],
        policy_name: str,
        q_mean_map: dict[str, float],
        seed: int,
        p5_two_stage_config: Mapping[str, Any] | None,
    ) -> tuple[str, ...]:
        if policy_name == "P1_punitive_iq_no_rerun":
            q_key = tuple(sorted(q_mean_map.items()))
            key: tuple[object, ...] = ("P1", candidates, q_key)
        elif policy_name == "P5_combined_twostage_nonpunitive":
            p5_cfg = dict(DEFAULT_P5_TWO_STAGE_CONFIG)
            if p5_two_stage_config:
                p5_cfg.update(p5_two_stage_config)
            p5_key = tuple(sorted((str(k), repr(v)) for k, v in p5_cfg.items()))
            key = ("P5", candidates, int(seed), p5_key)
        else:
            key = ("flat", candidates)
        cached = self._orders.get(key)
        if cached is not None:
            return cached
        ordered = tuple(
            _rank_for_policy(
                candidates,
                policy_name,
                q_mean_map,
                seed=seed,
                p5_two_stage_config=p5_two_stage_config,
            )
        )
        self._orders[key] = ordered
        return ordered

SCENARIO_FAMILIES = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S7")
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
DEFAULT_LOPO_LOSS_WEIGHTS = {
    "false_suppression_rate": 10.0,
    "missed_regression": 5.0,
    "wasted_flaky_alerts": 1.0,
    "rerun_cost_frac": 2.0,
}
DEFAULT_P5_TWO_STAGE_CONFIG = {
    "max_hops": 2,
    "include_inferred": True,
    "include_co_change": False,
    "coverage_mode": "tiered_after_mirror",
    "stage2_mode": "diverse_within_tier",
    "tie_break": "duration",
}


@dataclass(frozen=True)
class BugScenarioData:
    """One bug instance paired with observable pre-execution records and eval-only fault triggers."""

    project: str
    bug_id: int
    candidates: tuple[CandidateArchRecord, ...]
    fault_tests: frozenset[str]  # EVAL / SIMULATION TRUTH ONLY — never exposed to policies!


@dataclass(frozen=True)
class SimulatedBugEpisode:
    """Controlled `[SIMULATED JOINT]` latent truth + ordered prior builds + current-build outcomes."""

    scenario_name: str
    is_simulated: bool
    q_latent: dict[str, float]  # STRICTLY interior in (0, 1)
    prior_history: dict[str, tuple[bool, ...]]  # Chronological oldest->newest: True=flaky, False=stable
    prior_observations: dict[str, tuple[int, int]]  # Summary counts (n_stable, n_flaky) from prior_history
    initial_failed_tests: frozenset[str]
    true_failure_class: dict[str, str]
    rerun_outcomes_table: dict[str, tuple[bool, ...]]  # pre-drawn deterministic-by-seed reruns
    outage_active: bool


def compute_static_sole_coverers(candidates: Sequence[CandidateArchRecord]) -> set[str] | None:
    """Identify tests that uniquely cover >=1 statically impacted prod class before execution.

    Distinction:
    - A **static sole coverer** is observable pre-execution from `covered_impacted_prod`
      (it may or may not expose an actual bug).
    - A **fault-trigger test** (`bug.fault_tests`) is post-hoc ground truth and is NEVER
      accessed here.
    Returns `None` when NO candidate carries `covered_impacted_prod` (sole-coverer status
    is unknown; callers must represent it as `"unknown"`, not guess `False`).
    """
    prod_to_tests: dict[str, set[str]] = {}
    for c in candidates:
        for prod in c.covered_impacted_prod:
            prod_to_tests.setdefault(str(prod), set()).add(c.test_name)
    if not prod_to_tests:
        return None
    return {next(iter(ts)) for ts in prod_to_tests.values() if len(ts) == 1}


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
    intermittent_regression_prob: float = 0.30,
) -> SimulatedBugEpisode:
    """Generate one reproducible `[SIMULATED JOINT]` episode with ordered `prior_history`."""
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
            p_flaky_latent[ft] = 0.35

    q_latent: dict[str, float] = {}
    prior_hist: dict[str, tuple[bool, ...]] = {}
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
            n_b = int(rng.integers(0, 6))
            seq = tuple(bool(x) for x in (rng.random(n_b) < pf)) if n_b > 0 else ()
        elif scenario_name == "S7_nonstationary_drift" and t in faults:
            # Ordered drift: first 20 builds at 0.02, final 10 builds drifted to 0.35
            n_early = max(1, int(round(n_prior_builds * (2.0 / 3.0))))
            n_late = max(1, n_prior_builds - n_early)
            early = rng.random(n_early) < 0.02
            late = rng.random(n_late) < 0.35
            seq = tuple(bool(x) for x in np.concatenate([early, late]))
        elif scenario_name == "S6_deterministic_regression_on_flaky" and t in faults:
            # Explicit flaky history: 30 builds, 6 flips (20%), deterministically ordered by seed
            n_s6 = max(6, n_prior_builds)
            arr = np.zeros(n_s6, dtype=bool)
            arr[:6] = True
            rng.shuffle(arr)
            seq = tuple(bool(x) for x in arr)
        else:
            seq = tuple(bool(x) for x in (rng.random(n_prior_builds) < pf)) if n_prior_builds > 0 else ()

        prior_hist[t] = seq
        n_f = sum(1 for x in seq if x)
        prior_obs[t] = (len(seq) - n_f, n_f)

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
                rerun_table[t] = tuple([True] * k_pre_draw_reruns)
            elif t in flaky_set and scenario_name in (
                "S2_adversarial_25pct_fault_flaky",
                "S3_sole_coverer_flaky",
                "S4_cold_start_unseen",
                "S7_nonstationary_drift",
            ):
                intermittent = bool(rng.random() < intermittent_regression_prob)
                if intermittent:
                    rerun_table[t] = tuple(bool(rng.random() < pf) for _ in range(k_pre_draw_reruns))
                else:
                    rerun_table[t] = tuple([True] * k_pre_draw_reruns)
            else:
                rerun_table[t] = tuple([True] * k_pre_draw_reruns)
        elif t in env_victims:
            initial_failed.add(t)
            true_cls[t] = "environment_related"
            rerun_table[t] = tuple([True] * k_pre_draw_reruns)
        elif t in flaky_set:
            if bool(rng.random() < pf):
                initial_failed.add(t)
                true_cls[t] = "flaky_candidate"
                rerun_table[t] = tuple(bool(rng.random() < pf) for _ in range(k_pre_draw_reruns))

    return SimulatedBugEpisode(
        scenario_name=scenario_name,
        is_simulated=True,
        q_latent=q_latent,
        prior_history=prior_hist,
        prior_observations=prior_obs,
        initial_failed_tests=frozenset(initial_failed),
        true_failure_class=true_cls,
        rerun_outcomes_table=rerun_table,
        outage_active=outage_active,
    )


def _rank_for_policy(
    candidates: Sequence[CandidateArchRecord],
    policy_name: str,
    rel_estimates: dict[str, float],
    seed: int,
    p5_two_stage_config: Mapping[str, Any] | None = None,
) -> list[str]:
    if policy_name == "P1_punitive_iq_no_rerun":
        return [
            r.test_name
            for r in sorted(
                candidates,
                key=lambda r: (
                    -(r.static_relevance * rel_estimates[r.test_name] / (1.0 + math.log1p(max(r.duration_seconds, 0.0)))),
                    r.duration_seconds,
                    r.test_name,
                ),
            )
        ]
    if policy_name == "P5_combined_twostage_nonpunitive":
        p5_cfg = dict(DEFAULT_P5_TWO_STAGE_CONFIG)
        if p5_two_stage_config:
            p5_cfg.update(p5_two_stage_config)
        return [
            d.test_name
            for d in rank_two_stage(
                candidates,
                max_hops=int(p5_cfg["max_hops"]),
                include_inferred=bool(p5_cfg["include_inferred"]),
                include_co_change=bool(p5_cfg["include_co_change"]),
                coverage_mode=str(p5_cfg["coverage_mode"]),
                stage2_mode=str(p5_cfg["stage2_mode"]),
                tie_break=str(p5_cfg["tie_break"]),
                seed=seed,
            )
        ]
    # P0, P2, P3*, P4 preserve strong flat_dampened_v21 order (NO punitive demotion!)
    return [
        r.test_name
        for r in sorted(
            candidates,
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
    p5_two_stage_config: Mapping[str, Any] | None = None,
    eval_cache: EvalCache | None = None,
) -> dict[str, object]:
    """Run one policy causally on one simulated episode and return exact metrics.

    Oracle-leakage guarantee: `bug.fault_tests` is NEVER read before `run_build_triage` finishes.
    When `eval_cache` is supplied, immutable prior snapshots, coverer sets, ranked test tuples,
    and unchanged post-build Beta posteriors are reused with independent cloned estimators.
    """
    if eval_cache is not None:
        durations_cached, suite_dur, changed_coverers, sole_coverers = eval_cache.get_static_meta(bug.candidates)
        durations = durations_cached
    else:
        durations = {c.test_name: max(c.duration_seconds, 1e-3) for c in bug.candidates}
        suite_dur = sum(durations.values())
        changed_coverers = frozenset(c.test_name for c in bug.candidates if c.static_relevance > 0.0)
        sole_raw = compute_static_sole_coverers(bug.candidates)
        sole_coverers = frozenset(sole_raw) if sole_raw is not None else None

    primary_cap = suite_dur * primary_budget_frac
    rerun_cap = suite_dur * rerun_budget_frac

    estimators: dict[str, SequentialReliabilityEstimator] = {}
    rel_map: dict[str, ReliabilityEstimate] = {}
    q_mean_map: dict[str, float] = {}
    prior_keys: dict[str, tuple[float, float, float, int, int, int]] = {}
    for c in bug.candidates:
        hist = episode.prior_history[c.test_name]
        if eval_cache is not None:
            est, snap, pkey = eval_cache.get_prior_test_state(
                c.test_name, hist, prior_strength_kappa, recency_decay, global_prior_flaky_rate, ci_level
            )
        else:
            est = SequentialReliabilityEstimator(
                prior_flaky_prob=global_prior_flaky_rate,
                prior_strength_kappa=prior_strength_kappa,
                decay=recency_decay,
                ci_level=ci_level,
            )
            # Strictly chronological replay (oldest -> newest) so `decay < 1.0` tracks drift accurately!
            for is_flaky_obs in hist:
                est.update_flaky_observation(bool(is_flaky_obs))
            snap = est.estimate()
            pkey = est.posterior_key()
        estimators[c.test_name] = est
        rel_map[c.test_name] = snap
        q_mean_map[c.test_name] = snap.q_reliability_mean
        prior_keys[c.test_name] = pkey

    if eval_cache is not None:
        ordered_tuple = eval_cache.get_ordered_tests(
            bug.candidates, cfg.policy_name, q_mean_map, seed=seed, p5_two_stage_config=p5_two_stage_config
        )
        ordered: Sequence[str] = ordered_tuple
    else:
        ordered = _rank_for_policy(
            bug.candidates,
            cfg.policy_name,
            q_mean_map,
            seed=seed,
            p5_two_stage_config=p5_two_stage_config,
        )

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

    # --- Evaluation-only ground-truth section (NEVER visible to policy above) ---
    faults = set(bug.fault_tests)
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

    wasted_flaky = 0
    for d in decisions:
        if d.test_name in faults and d.classification in ("regression_associated", "inconclusive"):
            break
        if d.test_name not in faults and d.classification == "regression_associated":
            wasted_flaky += 1

    # Track BOTH TTFD definitions explicitly (undetected censored at suite_dur)
    ttfd_reg: float | None = None
    ttfd_surfaced: float | None = None
    elapsed_p = 0.0
    elapsed_r = 0.0
    for tname in res["executed_tests"]:
        elapsed_p += durations[tname]
        if tname in dec_by_test:
            d = dec_by_test[tname]
            elapsed_r += d.rerun_cost_seconds + d.canary_cost_seconds
            if tname in faults:
                if ttfd_surfaced is None and d.classification in ("regression_associated", "inconclusive"):
                    ttfd_surfaced = elapsed_p + elapsed_r
                if ttfd_reg is None and d.classification == "regression_associated":
                    ttfd_reg = elapsed_p + elapsed_r
                    break

    cov_by_tier: dict[str, list[float]] = {}
    for c in bug.candidates:
        est_post = estimators[c.test_name]
        if eval_cache is not None and est_post.posterior_key() == prior_keys[c.test_name]:
            post = rel_map[c.test_name]
        else:
            post = est_post.estimate()
        ql = episode.q_latent[c.test_name]
        hit = 1.0 if (post.q_ci_low <= ql <= post.q_ci_high) else 0.0
        cov_by_tier.setdefault(post.evidence_tier, []).append(hit)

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
        "ttfd_seconds": ttfd_reg if ttfd_reg is not None else float(suite_dur),
        "ttfd_found": 1.0 if ttfd_reg is not None else 0.0,
        "ttfd_surfaced_seconds": ttfd_surfaced if ttfd_surfaced is not None else float(suite_dur),
        "ttfd_surfaced_found": 1.0 if ttfd_surfaced is not None else 0.0,
        "wasted_flaky_alerts": float(wasted_flaky),
        "false_suppression_rate": float(false_suppression_rate),
        "missed_regression": float(missed_regression),
        "num_reruns": float(res["num_reruns"]),
        "primary_cost_seconds": float(res["primary_cost_seconds"]),
        "own_rerun_cost_seconds": float(res["own_rerun_cost_seconds"]),
        "canary_cost_seconds": float(res["canary_cost_seconds"]),
        "rerun_cost_seconds": float(res["rerun_cost_seconds"]),
        "total_cost_seconds": float(res["total_cost_seconds"]),
        "rerun_cost_frac": float(res["rerun_cost_seconds"] / max(suite_dur, 1e-9)),
        "total_cost_frac": float(res["total_cost_seconds"] / max(suite_dur, 1e-9)),
        "triage_pairs": triage_pairs,
        "q_latent_cov_by_tier": {k: float(np.mean(v)) for k, v in cov_by_tier.items()},
        "q_latent_cov_counts": {k: (sum(v), len(v)) for k, v in cov_by_tier.items()},
        "ordered_tests": tuple(ordered),
        "decisions": tuple(decisions),
    }


def tune_lopo_policy_thresholds(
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
    policy_name: str = "P4_selective_rerun_calibrated",
    ci_level: float = 0.90,
    flaky_flag_threshold: float = 0.10,
    k_max_reruns: int = 1,
    canary_min_observed_exec: int = 4,
    canary_min_observed_fails: int = 3,
    canary_fail_rate_trigger: float = 0.25,
    canary_min_probes: int = 2,
    loss_weights: Mapping[str, float] | None = None,
    p5_two_stage_config: Mapping[str, Any] | None = None,
    seed: int = 42,
    eval_cache: EvalCache | None = None,
) -> tuple[float, float]:
    """Select `(p_flaky_thr, uncertainty_thr)` strictly on non-held-out projects.

    Supports separate tuning for `P4_selective_rerun_calibrated` and
    `P5_combined_twostage_nonpunitive` under each policy's actual execution order.
    """
    for b in train_bugs:
        if b.project == held_out_project:
            raise AssertionError(f"LOPO leakage detected: held-out project '{held_out_project}' in train_bugs!")

    weights = dict(DEFAULT_LOPO_LOSS_WEIGHTS)
    if loss_weights:
        weights.update({k: float(v) for k, v in loss_weights.items()})

    best_score = float("inf")
    best_pair = (float(p_flaky_grid[0]), float(uncertainty_grid[0]))
    for p_thr in p_flaky_grid:
        for u_thr in uncertainty_grid:
            cfg = PolicyConfig(
                policy_name=policy_name,
                rerun_p_flaky_threshold=float(p_thr),
                rerun_uncertainty_threshold=float(u_thr),
                flaky_flag_threshold=flaky_flag_threshold,
                k_max_reruns=k_max_reruns,
                canary_min_observed_exec=canary_min_observed_exec,
                canary_min_observed_fails=canary_min_observed_fails,
                canary_fail_rate_trigger=canary_fail_rate_trigger,
                canary_min_probes=canary_min_probes,
                use_canary_probe=True,
                uncapped_reruns=False,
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
                        ci_level=ci_level,
                        seed=seed,
                        p5_two_stage_config=p5_two_stage_config,
                        eval_cache=eval_cache,
                    )
                    loss = (
                        weights["false_suppression_rate"] * float(m["false_suppression_rate"])
                        + weights["missed_regression"] * float(m["missed_regression"])
                        + weights["wasted_flaky_alerts"] * float(m["wasted_flaky_alerts"])
                        + weights["rerun_cost_frac"] * float(m["rerun_cost_frac"])
                    )
                    losses.append(loss)
            mean_loss = float(np.mean(losses)) if losses else float("inf")
            if mean_loss < best_score:
                best_score = mean_loss
                best_pair = (float(p_thr), float(u_thr))
    return best_pair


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
    ci_level: float = 0.90,
    seed: int = 42,
) -> tuple[float, float]:
    """Backward-compatible wrapper for `P4_selective_rerun_calibrated` LOPO tuning."""
    return tune_lopo_policy_thresholds(
        train_bugs=train_bugs,
        train_episodes_by_bug=train_episodes_by_bug,
        p_flaky_grid=p_flaky_grid,
        uncertainty_grid=uncertainty_grid,
        primary_budget_frac=primary_budget_frac,
        rerun_budget_frac=rerun_budget_frac,
        prior_strength_kappa=prior_strength_kappa,
        recency_decay=recency_decay,
        global_prior_flaky_rate=global_prior_flaky_rate,
        held_out_project=held_out_project,
        policy_name="P4_selective_rerun_calibrated",
        ci_level=ci_level,
        seed=seed,
    )


def compute_triage_macro_metrics(
    all_pairs: Sequence[tuple[str, str, float]],
) -> dict[str, object]:
    """Compute 4-way Macro-F1 (disclosing included/excluded classes), confusion matrix, and
    diagnosis-correctness confidence calibration (`1[y_true == y_pred]` vs `confidence`).
    """
    if not all_pairs:
        return {
            "n_decisions": 0,
            "macro_f1": float("nan"),
            "classes_present_in_macro_f1": [],
            "classes_excluded_zero_support": list(VALID_CLASSES),
            "per_class": {},
            "confusion_matrix": {},
            "diagnosis_correctness_brier": float("nan"),
            "diagnosis_correctness_log_loss": float("nan"),
            "diagnosis_correctness_adaptive_ece": float("nan"),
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
    included: list[str] = []
    excluded: list[str] = []
    per_class: dict[str, dict[str, float | int | None]] = {}
    for i, cname in enumerate(VALID_CLASSES):
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum() - tp)
        fn = int(cm[i, :].sum() - tp)
        support = tp + fn
        denom = 2 * tp + fp + fn
        prec = float(tp / (tp + fp)) if (tp + fp) > 0 else None
        rec = float(tp / (tp + fn)) if (tp + fn) > 0 else None
        f1 = float(2 * tp / denom) if denom > 0 else None
        per_class[cname] = {"support": support, "tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "f1": f1}
        if f1 is not None:
            f1s.append(f1)
            included.append(cname)
        else:
            excluded.append(cname)

    y_arr = np.asarray(corr_y, dtype=int)
    p_arr = np.asarray(corr_p, dtype=float)
    return {
        "n_decisions": len(all_pairs),
        "macro_f1": float(np.mean(f1s)) if f1s else float("nan"),
        "classes_present_in_macro_f1": included,
        "classes_excluded_zero_support": excluded,
        "per_class": per_class,
        "confusion_matrix": {
            VALID_CLASSES[r]: {VALID_CLASSES[c]: int(cm[r, c]) for c in range(len(VALID_CLASSES))}
            for r in range(len(VALID_CLASSES))
        },
        "diagnosis_correctness_brier": float(np.mean((p_arr - y_arr) ** 2)),
        "diagnosis_correctness_log_loss": safe_log_loss(y_arr, p_arr),
        "diagnosis_correctness_adaptive_ece": adaptive_expected_calibration_error(y_arr, p_arr, n_bins=10),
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
