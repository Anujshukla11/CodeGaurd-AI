"""Non-punitive 4-way failure triage & causal selective-rerun policies (`T-023`, `EXP-F-001`).

Hard failure-safety invariants enforced across ALL policies:
1. Historical flakiness is NEVER proof that a current failure is harmless.
2. `Fail -> Fail` (repeated deterministic failure on identical code) MUST remain
   `regression_associated` (unless a causal suite-wide outage probe confirmed an
   environment outage) and MUST NOT increment flaky evidence `beta` or degrade `Q(t)`.
3. `Fail -> Pass` marks `flaky_candidate` while ALWAYS preserving
   `initial_failure_recorded=True`, `suppressed_without_alert=False`, and `requires_review=True`.
4. A sole-coverer test is NEVER silently removed or unconditionally suppressed.
5. Every canary probe selects strictly from ALREADY-failed tests (zero future peeking).
6. When rerun budget is exhausted, the failure emits `inconclusive` (`rerun_budget_exhausted`),
   never silently dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from ml.test_reliability.sequential import ReliabilityEstimate, SequentialReliabilityEstimator

VALID_CLASSES = ("regression_associated", "flaky_candidate", "environment_related", "inconclusive")


@dataclass(frozen=True)
class PolicyConfig:
    """Explicitly labeled fixed vs. LOPO-tuned policy parameters."""

    policy_name: str
    # LOPO-tuned thresholds (for P4/P5); fixed defaults for reference policies
    rerun_p_flaky_threshold: float = 0.05
    rerun_uncertainty_threshold: float = 0.20
    # Fixed in advance (never tuned on held-out projects)
    flaky_flag_threshold: float = 0.10
    k_max_reruns: int = 1
    canary_min_observed_exec: int = 4
    canary_min_observed_fails: int = 3
    canary_fail_rate_trigger: float = 0.25
    use_canary_probe: bool = True
    uncapped_reruns: bool = False


@dataclass(frozen=True)
class FailureContext:
    """Strictly causal information visible for one test failure at decision time."""

    test_name: str
    duration_seconds: float
    is_changed_code_coverer: bool
    is_sole_coverer: bool
    reliability: ReliabilityEstimate
    observed_executed_so_far: int
    observed_failures_so_far: int


@dataclass
class CausalOutageState:
    """Tracks strictly past-only failures within ONE build for causal canary probing."""

    already_failed: list[tuple[str, float]] = field(default_factory=list)
    canary_probed: bool = False
    canary_test_name: str | None = None
    canary_rerun_cost_seconds: float = 0.0
    outage_confirmed_active: bool = False
    outage_ambiguous: bool = False


@dataclass(frozen=True)
class TriageDecision:
    """Evidence-backed, non-suppressing triage output for one failed test."""

    test_name: str
    classification: str
    confidence: float
    initial_failure_recorded: bool
    suppressed_without_alert: bool
    requires_review: bool
    num_reruns_executed: int
    rerun_cost_seconds: float
    rerun_outcomes: tuple[bool, ...]  # True = failed on rerun, False = passed on rerun
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    reliability_evidence_tier: str
    sole_coverer_warning: bool = False
    used_canary_probe: bool = False


def _clamp01(x: float) -> float:
    return round(max(0.0, min(1.0, float(x))), 4)


def _assert_safety_invariants(dec: TriageDecision) -> TriageDecision:
    """Runtime guard ensuring no policy ever hides or erases an initial failure."""
    if dec.classification not in VALID_CLASSES:
        raise ValueError(f"Invalid triage classification: {dec.classification}")
    if not dec.initial_failure_recorded:
        raise AssertionError("Safety violation: initial_failure_recorded must always be True.")
    if dec.suppressed_without_alert:
        raise AssertionError("Safety violation: suppressed_without_alert must always be False.")
    return dec


def _execute_reruns(
    test_name: str,
    duration_seconds: float,
    k_max: int,
    rerun_fn: Callable[[str, int], bool],
    remaining_budget: float,
    uncapped: bool,
) -> tuple[tuple[bool, ...], float, bool]:
    """Run up to `k_max` reruns strictly within remaining rerun budget.

    Returns `(rerun_outcomes, cost_spent, budget_exhausted)`.
    """
    outcomes: list[bool] = []
    spent = 0.0
    dur = max(float(duration_seconds), 0.0)
    exhausted = False
    for attempt in range(1, max(1, k_max) + 1):
        if not uncapped and (spent + dur > remaining_budget + 1e-12):
            exhausted = True
            break
        failed_again = bool(rerun_fn(test_name, attempt))
        outcomes.append(failed_again)
        spent += dur
        # Stop early on flip: Fail -> Pass already establishes flaky flip evidence
        if not failed_again:
            break
    return tuple(outcomes), spent, exhausted


def _maybe_probe_causal_canary(
    ctx: FailureContext,
    outage_state: CausalOutageState,
    cfg: PolicyConfig,
    rerun_fn: Callable[[str, int], bool],
    remaining_budget: float,
) -> float:
    """Probe the fastest ALREADY-failed test once if causal outage rate triggers.

    Never inspects unexecuted future tests. Returns rerun seconds consumed.
    """
    if not cfg.use_canary_probe or outage_state.canary_probed:
        return 0.0
    if (
        ctx.observed_executed_so_far < cfg.canary_min_observed_exec
        or ctx.observed_failures_so_far < cfg.canary_min_observed_fails
    ):
        return 0.0
    obs_rate = ctx.observed_failures_so_far / max(ctx.observed_executed_so_far, 1)
    if obs_rate < cfg.canary_fail_rate_trigger or not outage_state.already_failed:
        return 0.0

    # Strictly select fastest ALREADY-failed test — zero peeking at future tests!
    canary_name, canary_dur = min(outage_state.already_failed, key=lambda item: (item[1], item[0]))
    outage_state.canary_probed = True
    outage_state.canary_test_name = canary_name
    if not cfg.uncapped_reruns and canary_dur > remaining_budget + 1e-12:
        outage_state.outage_ambiguous = True
        return 0.0

    canary_failed_again = bool(rerun_fn(canary_name, 1))
    outage_state.canary_rerun_cost_seconds = canary_dur
    # Note: in a real build, if a suite-wide burst (>=25% failing) repeats Fail->Fail on a
    # canary, treat it as an environment-level outage hypothesis needing review rather than
    # burning budget rerunning every single failing test.
    if canary_failed_again:
        outage_state.outage_confirmed_active = True
    else:
        outage_state.outage_ambiguous = True
    return canary_dur


def triage_single_failure(
    ctx: FailureContext,
    cfg: PolicyConfig,
    rerun_fn: Callable[[str, int], bool],
    remaining_rerun_budget: float,
    outage_state: CausalOutageState,
    estimator: SequentialReliabilityEstimator | None = None,
) -> tuple[TriageDecision, float]:
    """Classify one failed test under `cfg`, returning `(decision, rerun_cost_spent)`.

    Updates `estimator` ONLY via `update_rerun_pair` after real rerun outcomes exist
    (`Fail->Fail` never degrades `Q(t)`). Never mutates `estimator` during read-only flags.
    """
    rel = ctx.reliability
    missing: list[str] = []
    if rel.n_observations == 0:
        missing.append("prior_ci_history")
    if rel.runtime_std is None:
        missing.append("runtime_variance")

    # Record current failure into strictly causal history before any canary decision
    outage_state.already_failed.append((ctx.test_name, ctx.duration_seconds))
    sole_warn = ctx.is_sole_coverer

    # P0 / P1: naive triage (0 reruns, every failure -> regression_associated)
    if cfg.policy_name in ("P0_ordinary_no_reliability", "P1_punitive_iq_no_rerun"):
        return (
            _assert_safety_invariants(
                TriageDecision(
                    test_name=ctx.test_name,
                    classification="regression_associated",
                    confidence=0.5,
                    initial_failure_recorded=True,
                    suppressed_without_alert=False,
                    requires_review=True,
                    num_reruns_executed=0,
                    rerun_cost_seconds=0.0,
                    rerun_outcomes=(),
                    evidence_reasons=("Naive triage reports every failure as regression_associated (0 reruns)",),
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                )
            ),
            0.0,
        )

    # P2: non-punitive 4-way cautious flag (0 reruns, never suppresses or drops sole coverer!)
    if cfg.policy_name == "P2_nonpunitive_flag_no_rerun":
        obs_rate = ctx.observed_failures_so_far / max(ctx.observed_executed_so_far, 1)
        if (
            ctx.observed_executed_so_far >= cfg.canary_min_observed_exec
            and ctx.observed_failures_so_far >= cfg.canary_min_observed_fails
            and obs_rate >= cfg.canary_fail_rate_trigger
        ):
            cls_name = "environment_related"
            conf = _clamp01(min(0.85, 0.5 + 0.5 * obs_rate))
            reasons = (
                f"Causal burst failure rate so far: {ctx.observed_failures_so_far}/{ctx.observed_executed_so_far} ({obs_rate:.1%})",
                "Zero reruns executed; initial failure retained for review",
            )
        elif rel.evidence_tier == "cold_start":
            cls_name = "inconclusive"
            conf = 0.4
            reasons = (
                "Cold-start test has zero prior CI history; cannot judge flakiness safely without rerun",
                "Initial failure retained for review",
            )
        elif rel.p_flaky_mean >= cfg.flaky_flag_threshold:
            if ctx.is_sole_coverer:
                cls_name = "inconclusive"
                conf = _clamp01(0.5 - 0.5 * rel.uncertainty_width)
                reasons = (
                    f"Elevated flaky prior P(flaky)={rel.p_flaky_mean:.3f}, BUT test is sole coverer — kept inconclusive, never dismissed",
                )
            else:
                cls_name = "flaky_candidate"
                conf = _clamp01(min(0.85, rel.p_flaky_mean + 0.35 * (1.0 - rel.uncertainty_width)))
                reasons = (
                    f"Prior P(flaky)={rel.p_flaky_mean:.3f} >= {cfg.flaky_flag_threshold:.2f} ({rel.evidence_tier})",
                    "Flagged without rerun; initial failure preserved for review (not confirmed benign)",
                )
        else:
            cls_name = "regression_associated"
            conf = _clamp01(max(0.5, rel.q_reliability_mean - 0.2 * rel.uncertainty_width))
            reasons = (
                f"Low prior P(flaky)={rel.p_flaky_mean:.3f} ({rel.evidence_tier})",
                "No burst outage signal observed so far",
            )

        return (
            _assert_safety_invariants(
                TriageDecision(
                    test_name=ctx.test_name,
                    classification=cls_name,
                    confidence=conf,
                    initial_failure_recorded=True,
                    suppressed_without_alert=False,
                    requires_review=True,
                    num_reruns_executed=0,
                    rerun_cost_seconds=0.0,
                    rerun_outcomes=(),
                    evidence_reasons=reasons,
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                )
            ),
            0.0,
        )

    # P3 (rerun-all) and P4/P5 (causal selective rerun)
    spent_total = 0.0
    used_canary = False
    is_selective = cfg.policy_name in (
        "P4_selective_rerun_calibrated",
        "P5_combined_twostage_nonpunitive",
    )

    if is_selective:
        canary_cost = _maybe_probe_causal_canary(
            ctx, outage_state, cfg, rerun_fn, remaining_rerun_budget
        )
        if canary_cost > 0.0:
            spent_total += canary_cost
            remaining_rerun_budget = max(0.0, remaining_rerun_budget - canary_cost)
            used_canary = True

        if outage_state.outage_confirmed_active:
            return (
                _assert_safety_invariants(
                    TriageDecision(
                        test_name=ctx.test_name,
                        classification="environment_related",
                        confidence=0.80,
                        initial_failure_recorded=True,
                        suppressed_without_alert=False,
                        requires_review=True,
                        num_reruns_executed=0,
                        rerun_cost_seconds=spent_total,
                        rerun_outcomes=(),
                        evidence_reasons=(
                            f"Causal canary probe on already-failed {outage_state.canary_test_name} repeated Fail->Fail during burst outage",
                            "Initial failure retained for review; bulk reruns skipped to save CI budget",
                        ),
                        missing_inputs=tuple(missing),
                        reliability_evidence_tier=rel.evidence_tier,
                        sole_coverer_warning=sole_warn,
                        used_canary_probe=used_canary,
                    )
                ),
                spent_total,
            )

        if outage_state.outage_ambiguous:
            return (
                _assert_safety_invariants(
                    TriageDecision(
                        test_name=ctx.test_name,
                        classification="inconclusive",
                        confidence=0.45,
                        initial_failure_recorded=True,
                        suppressed_without_alert=False,
                        requires_review=True,
                        num_reruns_executed=0,
                        rerun_cost_seconds=spent_total,
                        rerun_outcomes=(),
                        evidence_reasons=(
                            "Burst failure alert triggered with ambiguous/unverified canary; kept inconclusive for review",
                        ),
                        missing_inputs=tuple(missing),
                        reliability_evidence_tier=rel.evidence_tier,
                        sole_coverer_warning=sole_warn,
                        used_canary_probe=used_canary,
                    )
                ),
                spent_total,
            )

        needs_rerun = (
            rel.p_flaky_mean >= cfg.rerun_p_flaky_threshold
            or rel.uncertainty_width >= cfg.rerun_uncertainty_threshold
            or ctx.is_sole_coverer
        )
        if not needs_rerun:
            return (
                _assert_safety_invariants(
                    TriageDecision(
                        test_name=ctx.test_name,
                        classification="regression_associated",
                        confidence=_clamp01(max(0.55, rel.q_reliability_mean - 0.1 * rel.uncertainty_width)),
                        initial_failure_recorded=True,
                        suppressed_without_alert=False,
                        requires_review=True,
                        num_reruns_executed=0,
                        rerun_cost_seconds=spent_total,
                        rerun_outcomes=(),
                        evidence_reasons=(
                            f"Low flaky prior ({rel.p_flaky_mean:.3f} < {cfg.rerun_p_flaky_threshold:.2f}) and narrow uncertainty ({rel.uncertainty_width:.3f} < {cfg.rerun_uncertainty_threshold:.2f})",
                            "Reported directly as regression_associated without spending rerun budget",
                        ),
                        missing_inputs=tuple(missing),
                        reliability_evidence_tier=rel.evidence_tier,
                        sole_coverer_warning=sole_warn,
                        used_canary_probe=used_canary,
                    )
                ),
                spent_total,
            )

    # Execute reruns (strictly budget-bounded unless uncapped_reruns=True reference)
    outcomes, rerun_cost, exhausted = _execute_reruns(
        test_name=ctx.test_name,
        duration_seconds=ctx.duration_seconds,
        k_max=cfg.k_max_reruns,
        rerun_fn=rerun_fn,
        remaining_budget=remaining_rerun_budget,
        uncapped=cfg.uncapped_reruns,
    )
    spent_total += rerun_cost

    if not outcomes and exhausted:
        return (
            _assert_safety_invariants(
                TriageDecision(
                    test_name=ctx.test_name,
                    classification="inconclusive",
                    confidence=0.40,
                    initial_failure_recorded=True,
                    suppressed_without_alert=False,
                    requires_review=True,
                    num_reruns_executed=0,
                    rerun_cost_seconds=spent_total,
                    rerun_outcomes=(),
                    evidence_reasons=(
                        "rerun_budget_exhausted: insufficient remaining CI rerun budget",
                        "Initial failure preserved and surfaced as inconclusive (never silently dropped)",
                    ),
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                    used_canary_probe=used_canary,
                )
            ),
            spent_total,
        )

    # Process rerun outcomes safely: Fail->Fail NEVER degrades Q(t) or gets dismissed!
    if all(outcomes):
        if estimator is not None:
            estimator.update_rerun_pair(True, True, duration_seconds=ctx.duration_seconds)
        reasons_list = [
            f"Repeated deterministic failure across {len(outcomes)} rerun(s) on identical code (Fail->Fail)",
            "Historical flakiness never overrides repeated failure; Q(t) NOT degraded",
        ]
        if rel.p_flaky_mean >= cfg.flaky_flag_threshold:
            reasons_list.append(
                f"Note: test has elevated prior P(flaky)={rel.p_flaky_mean:.3f} yet repeated failure keeps it regression_associated"
            )
        return (
            _assert_safety_invariants(
                TriageDecision(
                    test_name=ctx.test_name,
                    classification="regression_associated",
                    confidence=_clamp01(0.75 + 0.10 * min(len(outcomes), 2)),
                    initial_failure_recorded=True,
                    suppressed_without_alert=False,
                    requires_review=True,
                    num_reruns_executed=len(outcomes),
                    rerun_cost_seconds=spent_total,
                    rerun_outcomes=outcomes,
                    evidence_reasons=tuple(reasons_list),
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                    used_canary_probe=used_canary,
                )
            ),
            spent_total,
        )

    # Flip observed (Fail -> Pass): flaky_candidate — NEVER erase initial failure!
    if estimator is not None:
        estimator.update_rerun_pair(True, False, duration_seconds=ctx.duration_seconds)
    flip_reasons = [
        f"Outcome flip observed on identical code (initial Fail -> rerun outcomes={outcomes})",
        "Initial failure preserved; classified as flaky_candidate (NOT confirmed benign)",
    ]
    if sole_warn:
        flip_reasons.append(
            "sole_coverer_warning: test is the sole mapped coverer of changed code; manual review required"
        )
    return (
        _assert_safety_invariants(
            TriageDecision(
                test_name=ctx.test_name,
                classification="flaky_candidate",
                confidence=_clamp01(0.65 + 0.20 * min(rel.p_flaky_mean, 1.0)),
                initial_failure_recorded=True,
                suppressed_without_alert=False,
                requires_review=True,
                num_reruns_executed=len(outcomes),
                rerun_cost_seconds=spent_total,
                rerun_outcomes=outcomes,
                evidence_reasons=tuple(flip_reasons),
                missing_inputs=tuple(missing),
                reliability_evidence_tier=rel.evidence_tier,
                sole_coverer_warning=sole_warn,
                used_canary_probe=used_canary,
            )
        ),
        spent_total,
    )


def run_build_triage(
    ordered_tests: Sequence[str],
    durations: dict[str, float],
    initial_failed_tests: set[str],
    rerun_fn: Callable[[str, int], bool],
    reliability_by_test: dict[str, ReliabilityEstimate],
    cfg: PolicyConfig,
    primary_budget_seconds: float,
    rerun_budget_seconds: float,
    changed_coverers: set[str] = frozenset(),
    sole_coverers: set[str] = frozenset(),
    estimators: dict[str, SequentialReliabilityEstimator] | None = None,
) -> dict[str, object]:
    """Simulate executing one build strictly causally within primary + rerun budgets."""
    executed_tests: list[str] = []
    decisions: list[TriageDecision] = []
    outage_state = CausalOutageState()

    primary_spent = 0.0
    rerun_spent = 0.0
    obs_exec = 0
    obs_fail = 0
    total_reruns = 0

    for tname in ordered_tests:
        dur = max(float(durations.get(tname, 0.01)), 1e-6)
        if primary_spent + dur > primary_budget_seconds + 1e-12:
            break
        primary_spent += dur
        obs_exec += 1
        executed_tests.append(tname)

        est = estimators.get(tname) if estimators is not None else None
        if tname not in initial_failed_tests:
            if est is not None:
                est.update_duration(dur)
            continue

        obs_fail += 1
        ctx = FailureContext(
            test_name=tname,
            duration_seconds=dur,
            is_changed_code_coverer=(tname in changed_coverers),
            is_sole_coverer=(tname in sole_coverers),
            reliability=reliability_by_test[tname],
            observed_executed_so_far=obs_exec,
            observed_failures_so_far=obs_fail,
        )
        rem_rerun = max(0.0, rerun_budget_seconds - rerun_spent)
        dec, cost = triage_single_failure(
            ctx=ctx,
            cfg=cfg,
            rerun_fn=rerun_fn,
            remaining_rerun_budget=rem_rerun,
            outage_state=outage_state,
            estimator=est,
        )
        decisions.append(dec)
        rerun_spent += cost
        total_reruns += dec.num_reruns_executed + (1 if dec.used_canary_probe and outage_state.canary_rerun_cost_seconds > 0 else 0)

    return {
        "executed_tests": executed_tests,
        "decisions": decisions,
        "primary_cost_seconds": primary_spent,
        "rerun_cost_seconds": rerun_spent,
        "total_cost_seconds": primary_spent + rerun_spent,
        "num_reruns": total_reruns,
        "canary_probed": outage_state.canary_probed,
        "canary_test_name": outage_state.canary_test_name,
        "outage_confirmed": outage_state.outage_confirmed_active,
    }
