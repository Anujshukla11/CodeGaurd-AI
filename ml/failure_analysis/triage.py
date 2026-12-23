"""Non-punitive 4-way failure triage & causal selective-rerun policies (`T-023`, `EXP-F-001`).

Hard failure-safety invariants enforced across ALL policies:
1. Historical flakiness is NEVER proof that a current failure is harmless.
2. `Fail -> Fail` (repeated deterministic failure on identical code) MUST remain
   `regression_associated` (unless a multi-canary causal suite-wide outage alert
   confirmed a correlated burst AND the test is NOT a known sole coverer) and
   MUST NOT increment flaky evidence `beta` or degrade `Q(t)`.
3. `Fail -> Pass` marks `flaky_candidate` while ALWAYS preserving
   `initial_failure_recorded=True`, `suppressed_without_alert=False`, and `requires_review=True`.
4. A sole-coverer test (derived strictly from pre-execution static/coverage data,
   NEVER from oracle fault-trigger labels) is NEVER silently removed, downgraded to
   `environment_related`, or unconditionally suppressed.
5. Unknown sole-coverer status (`is_sole_coverer=None`, e.g., coverage unavailable)
   is represented explicitly as `"unknown"` and handled conservatively.
6. Every canary probe selects strictly from ALREADY-failed, NOT-yet-rerun tests
   (zero future peeking), requires `>= canary_min_probes` (default `2`) distinct
   confirming `Fail -> Fail` probes before confirming a burst outage, updates each
   probed canary's own `SequentialReliabilityEstimator` consistently via
   `update_rerun_pair`, and attributes canary duration explicitly via
   `canary_test_names` / `canary_cost_seconds` rather than inflating another test's
   own `rerun_cost_seconds`.
7. An ambiguous canary (`Fail -> Pass`) or unaffordable canary NEVER freezes later
   failures from normal rerun triage; when remaining rerun budget is exhausted, the
   failure emits `inconclusive` (`rerun_budget_exhausted`), never silently dropped.

Known limitation disclosed honestly:
- Even requiring 2 distinct repeating already-failed canaries cannot distinguish
  two simultaneous deterministic regressions (or 1 regression + 1 persistent flaky
  test) from a persistent infrastructure outage during a >=25% failure burst.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from ml.test_reliability.sequential import ReliabilityEstimate, SequentialReliabilityEstimator

VALID_CLASSES = ("regression_associated", "flaky_candidate", "environment_related", "inconclusive")
VALID_SOLE_COVERER_STATUS = ("sole", "non_sole", "unknown")
P3_POLICY_NAMES = (
    "P3_rerun_all",
    "P3_rerun_all_k1_capped",
    "P3_rerun_all_k2_capped",
    "P3_rerun_all_k1_uncapped",
    "P3_rerun_all_k2_uncapped",
)
VALID_POLICY_NAMES = (
    "P0_ordinary_no_reliability",
    "P1_punitive_iq_no_rerun",
    "P2_nonpunitive_flag_no_rerun",
    *P3_POLICY_NAMES,
    "P4_selective_rerun_calibrated",
    "P5_combined_twostage_nonpunitive",
)


def _sole_status(is_sole_coverer: bool | None) -> str:
    if is_sole_coverer is True:
        return "sole"
    if is_sole_coverer is False:
        return "non_sole"
    return "unknown"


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
    canary_min_probes: int = 2
    use_canary_probe: bool = True
    uncapped_reruns: bool = False

    def __post_init__(self) -> None:
        if self.policy_name not in VALID_POLICY_NAMES:
            raise ValueError(f"Unknown policy_name: '{self.policy_name}'")
        if self.canary_min_probes < 1:
            raise ValueError(f"canary_min_probes must be >= 1, got {self.canary_min_probes}")


@dataclass(frozen=True)
class FailureContext:
    """Strictly causal information visible for one test failure at decision time."""

    test_name: str
    duration_seconds: float
    is_changed_code_coverer: bool
    is_sole_coverer: bool | None  # None = coverage/change mapping unavailable ("unknown")
    reliability: ReliabilityEstimate
    observed_executed_so_far: int
    observed_failures_so_far: int


@dataclass
class CausalOutageState:
    """Tracks strictly past-only failures and canary probes within ONE build."""

    already_failed: list[tuple[str, float]] = field(default_factory=list)
    already_rerun_tests: set[str] = field(default_factory=set)
    canary_results: dict[str, bool] = field(default_factory=dict)  # test_name -> failed_again
    canary_costs: dict[str, float] = field(default_factory=dict)  # test_name -> duration spent
    canary_events: list[dict[str, object]] = field(default_factory=list)
    canary_probe_attempted: bool = False
    outage_confirmed_active: bool = False
    outage_ambiguous: bool = False
    outage_budget_blocked: bool = False

    @property
    def canary_probed(self) -> bool:
        return bool(self.canary_results)

    @property
    def canary_test_name(self) -> str | None:
        return next(iter(self.canary_results), None)

    @property
    def canary_test_names(self) -> tuple[str, ...]:
        return tuple(self.canary_results.keys())

    @property
    def canary_rerun_cost_seconds(self) -> float:
        return float(sum(self.canary_costs.values()))


@dataclass(frozen=True)
class TriageDecision:
    """Evidence-backed, non-suppressing triage output for one failed test."""

    test_name: str
    classification: str
    confidence: float
    initial_failure_recorded: bool
    suppressed_without_alert: bool
    requires_review: bool
    num_reruns_executed: int  # Own reruns for THIS test (excluding canary probes of other tests)
    rerun_cost_seconds: float  # Own rerun cost for THIS test (excluding canary probe cost)
    rerun_outcomes: tuple[bool, ...]  # True = failed on rerun, False = passed on rerun
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    reliability_evidence_tier: str
    sole_coverer_warning: bool = False
    sole_coverer_status: str = "unknown"  # "sole" | "non_sole" | "unknown"
    used_canary_probe: bool = False
    canary_test_name: str | None = None
    canary_test_names: tuple[str, ...] = ()
    canary_cost_seconds: float = 0.0
    suspected_env_outage: bool = False


def _clamp01(x: float) -> float:
    return round(max(0.0, min(1.0, float(x))), 4)


def _assert_safety_invariants(dec: TriageDecision) -> TriageDecision:
    """Runtime guard ensuring no policy ever hides or erases an initial failure."""
    if dec.classification not in VALID_CLASSES:
        raise ValueError(f"Invalid triage classification: {dec.classification}")
    if dec.sole_coverer_status not in VALID_SOLE_COVERER_STATUS:
        raise ValueError(f"Invalid sole_coverer_status: {dec.sole_coverer_status}")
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


def _maybe_probe_causal_canaries(
    ctx: FailureContext,
    outage_state: CausalOutageState,
    cfg: PolicyConfig,
    rerun_fn: Callable[[str, int], bool],
    remaining_budget: float,
    estimators: dict[str, SequentialReliabilityEstimator] | None,
) -> tuple[tuple[str, ...], float]:
    """Probe up to `cfg.canary_min_probes` distinct fastest ALREADY-failed tests.

    Strict rules:
    - Zero peeking at future unexecuted tests.
    - Never re-probe a test already rerun earlier in the build.
    - A single `Fail->Fail` test CANNOT confirm a suite-wide outage when `canary_min_probes >= 2`.
    - Each canary's rerun outcome updates that canary's own `estimator` via `update_rerun_pair`
      (`Fail->Fail` increments `n_deterministic_fail_events`, NEVER degrades `Q(t)`!).
    - Unaffordable probes do NOT exceed budget and do NOT freeze subsequent normal triage.
    """
    if not cfg.use_canary_probe or outage_state.canary_probe_attempted:
        return (), 0.0
    if (
        ctx.observed_executed_so_far < cfg.canary_min_observed_exec
        or ctx.observed_failures_so_far < cfg.canary_min_observed_fails
    ):
        return (), 0.0
    obs_rate = ctx.observed_failures_so_far / max(ctx.observed_executed_so_far, 1)
    if obs_rate < cfg.canary_fail_rate_trigger or not outage_state.already_failed:
        return (), 0.0

    outage_state.canary_probe_attempted = True
    # Candidates strictly from ALREADY-failed tests not yet rerun, fastest first
    eligible = sorted(
        [
            (name, dur)
            for name, dur in outage_state.already_failed
            if name not in outage_state.already_rerun_tests and name not in outage_state.canary_results
        ],
        key=lambda item: (item[1], item[0]),
    )

    probed_now: list[str] = []
    spent = 0.0
    rem = max(0.0, float(remaining_budget))
    budget_shortfall = False

    for cname, cdur in eligible:
        if len(outage_state.canary_results) >= cfg.canary_min_probes:
            break
        dur = max(float(cdur), 0.0)
        if not cfg.uncapped_reruns and (dur > rem + 1e-12):
            budget_shortfall = True
            continue
        failed_again = bool(rerun_fn(cname, 1))
        rem = max(0.0, rem - dur)
        spent += dur
        outage_state.already_rerun_tests.add(cname)
        outage_state.canary_results[cname] = failed_again
        outage_state.canary_costs[cname] = dur
        outage_state.canary_events.append(
            {
                "test_name": cname,
                "failed_again": failed_again,
                "cost_seconds": dur,
                "triggered_at_test": ctx.test_name,
            }
        )
        probed_now.append(cname)
        # Update the probed canary's own reliability estimator consistently
        if estimators is not None and cname in estimators:
            estimators[cname].update_rerun_pair(True, failed_again, duration_seconds=dur)

    results = list(outage_state.canary_results.values())
    if any(not v for v in results):
        # At least one canary flipped Fail->Pass -> burst is mixed/transient, NOT confirmed outage!
        # Do NOT freeze later failures; they continue through normal selective rerun triage.
        outage_state.outage_ambiguous = True
        outage_state.outage_confirmed_active = False
    elif len(results) >= cfg.canary_min_probes and all(results):
        outage_state.outage_confirmed_active = True
        outage_state.outage_ambiguous = False
    else:
        # Insufficient confirming probes (e.g., budget-blocked or too few distinct un-rerun tests)
        outage_state.outage_confirmed_active = False
        if budget_shortfall or len(results) < cfg.canary_min_probes:
            outage_state.outage_budget_blocked = True

    return tuple(probed_now), spent


def triage_single_failure(
    ctx: FailureContext,
    cfg: PolicyConfig,
    rerun_fn: Callable[[str, int], bool],
    remaining_rerun_budget: float,
    outage_state: CausalOutageState,
    estimator: SequentialReliabilityEstimator | None = None,
    estimators_by_test: dict[str, SequentialReliabilityEstimator] | None = None,
) -> tuple[TriageDecision, float]:
    """Classify one failed test under `cfg`, returning `(decision, total_rerun_cost_spent)`.

    `total_rerun_cost_spent = decision.rerun_cost_seconds + decision.canary_cost_seconds`.
    Updates estimators ONLY via `update_rerun_pair` after real rerun outcomes exist
    (`Fail->Fail` never degrades `Q(t)`). Never mutates estimators during read-only flags.
    """
    rel = ctx.reliability
    sole_status = _sole_status(ctx.is_sole_coverer)
    sole_warn = ctx.is_sole_coverer is True

    missing: list[str] = []
    if rel.n_observations == 0:
        missing.append("prior_ci_history")
    if rel.runtime_std is None:
        missing.append("runtime_variance")
    if ctx.is_sole_coverer is None:
        missing.append("sole_coverer_coverage_mapping")

    # Record current failure into strictly causal history before any canary decision
    outage_state.already_failed.append((ctx.test_name, ctx.duration_seconds))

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
                    sole_coverer_status=sole_status,
                )
            ),
            0.0,
        )

    # P2: non-punitive 4-way cautious flag (0 reruns, never suppresses or drops sole/unknown coverer!)
    if cfg.policy_name == "P2_nonpunitive_flag_no_rerun":
        obs_rate = ctx.observed_failures_so_far / max(ctx.observed_executed_so_far, 1)
        is_burst = (
            ctx.observed_executed_so_far >= cfg.canary_min_observed_exec
            and ctx.observed_failures_so_far >= cfg.canary_min_observed_fails
            and obs_rate >= cfg.canary_fail_rate_trigger
        )
        if is_burst and ctx.is_sole_coverer is not True:
            cls_name = "environment_related"
            conf = _clamp01(min(0.85, 0.5 + 0.5 * obs_rate))
            reasons = (
                f"Causal burst failure rate so far: {ctx.observed_failures_so_far}/{ctx.observed_executed_so_far} ({obs_rate:.1%})",
                "Zero reruns executed; initial failure retained for review",
            )
            if ctx.is_changed_code_coverer:
                reasons = reasons + ("Note: test statically covers changed code; verify after CI health check",)
        elif is_burst and ctx.is_sole_coverer is True:
            cls_name = "inconclusive"
            conf = 0.45
            reasons = (
                f"Causal burst failure rate so far ({obs_rate:.1%}), BUT test is a static sole coverer — kept inconclusive, never downgraded",
            )
        elif rel.evidence_tier == "cold_start":
            cls_name = "inconclusive"
            conf = 0.4
            reasons = (
                "Cold-start test has zero prior CI history; cannot judge flakiness safely without rerun",
                "Initial failure retained for review",
            )
        elif rel.p_flaky_mean >= cfg.flaky_flag_threshold:
            if ctx.is_sole_coverer is True:
                cls_name = "inconclusive"
                conf = _clamp01(0.5 - 0.5 * rel.uncertainty_width)
                reasons = (
                    f"Elevated flaky prior P(flaky)={rel.p_flaky_mean:.3f}, BUT test is a static sole coverer — kept inconclusive, never dismissed",
                )
            elif ctx.is_sole_coverer is None:
                cls_name = "inconclusive"
                conf = _clamp01(0.45 - 0.3 * rel.uncertainty_width)
                reasons = (
                    f"Elevated flaky prior P(flaky)={rel.p_flaky_mean:.3f}, BUT sole-coverer status is unknown (no coverage mapping) — kept inconclusive",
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
                    sole_coverer_status=sole_status,
                    suspected_env_outage=is_burst,
                )
            ),
            0.0,
        )

    # P3 (rerun-all) and P4/P5 (causal selective rerun)
    canary_names_now: tuple[str, ...] = ()
    canary_cost_now = 0.0
    used_canary = False
    is_selective = cfg.policy_name in (
        "P4_selective_rerun_calibrated",
        "P5_combined_twostage_nonpunitive",
    )
    est_map = estimators_by_test
    if est_map is None and estimator is not None:
        est_map = {ctx.test_name: estimator}

    if is_selective:
        canary_names_now, canary_cost_now = _maybe_probe_causal_canaries(
            ctx=ctx,
            outage_state=outage_state,
            cfg=cfg,
            rerun_fn=rerun_fn,
            remaining_budget=remaining_rerun_budget,
            estimators=est_map,
        )
        if canary_names_now:
            used_canary = True
            remaining_rerun_budget = max(0.0, remaining_rerun_budget - canary_cost_now)

        # Confirmed multi-canary burst outage: downgrade ONLY non-sole-coverer tests
        # that were NOT individually confirmed Fail->Fail as a canary probe.
        if outage_state.outage_confirmed_active and ctx.is_sole_coverer is not True:
            canary_self_failed = outage_state.canary_results.get(ctx.test_name) is True
            if not canary_self_failed:
                reasons_env = [
                    (
                        f"Multi-canary burst outage confirmed by {len(outage_state.canary_results)} "
                        f"distinct already-failed probe(s) repeating Fail->Fail: "
                        f"{list(outage_state.canary_test_names)}"
                    ),
                    "Initial failure retained for review; bulk reruns skipped to conserve CI budget",
                ]
                if ctx.is_changed_code_coverer:
                    reasons_env.append(
                        "changed_code_coverer_warning: test statically covers changed code; inspect after CI health check"
                    )
                if ctx.is_sole_coverer is None:
                    reasons_env.append(
                        "Note: sole-coverer status unknown (coverage mapping unavailable)"
                    )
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
                            rerun_cost_seconds=0.0,
                            rerun_outcomes=(),
                            evidence_reasons=tuple(reasons_env),
                            missing_inputs=tuple(missing),
                            reliability_evidence_tier=rel.evidence_tier,
                            sole_coverer_warning=sole_warn,
                            sole_coverer_status=sole_status,
                            used_canary_probe=used_canary,
                            canary_test_name=canary_names_now[0] if canary_names_now else None,
                            canary_test_names=canary_names_now,
                            canary_cost_seconds=canary_cost_now,
                            suspected_env_outage=True,
                        )
                    ),
                    canary_cost_now,
                )

        # If this test was ALREADY probed as a canary just now (at this exact burst step),
        # reuse its observed rerun outcome rather than paying to rerun it a second time!
        if ctx.test_name in outage_state.canary_results:
            c_failed_again = outage_state.canary_results[ctx.test_name]
            env_suspected = (
                outage_state.outage_confirmed_active
                or outage_state.outage_ambiguous
                or outage_state.outage_budget_blocked
            )
            if c_failed_again:
                cls_self = (
                    "regression_associated"
                    if (ctx.is_sole_coverer is True or not outage_state.outage_confirmed_active)
                    else "environment_related"
                )
                self_reasons = [
                    "Test served as a causal canary probe and repeated Fail->Fail on identical code",
                    "Canary probe updated test estimator without degrading Q(t)",
                ]
                if cls_self == "regression_associated" and outage_state.outage_confirmed_active:
                    self_reasons.append(
                        "sole_coverer_warning: retained as regression_associated despite suspected environment outage"
                    )
                return (
                    _assert_safety_invariants(
                        TriageDecision(
                            test_name=ctx.test_name,
                            classification=cls_self,
                            confidence=0.75 if cls_self == "regression_associated" else 0.70,
                            initial_failure_recorded=True,
                            suppressed_without_alert=False,
                            requires_review=True,
                            num_reruns_executed=0,
                            rerun_cost_seconds=0.0,
                            rerun_outcomes=(True,),
                            evidence_reasons=tuple(self_reasons),
                            missing_inputs=tuple(missing),
                            reliability_evidence_tier=rel.evidence_tier,
                            sole_coverer_warning=sole_warn,
                            sole_coverer_status=sole_status,
                            used_canary_probe=used_canary,
                            canary_test_name=canary_names_now[0] if canary_names_now else ctx.test_name,
                            canary_test_names=canary_names_now or (ctx.test_name,),
                            canary_cost_seconds=canary_cost_now,
                            suspected_env_outage=env_suspected,
                        )
                    ),
                    canary_cost_now,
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
                        num_reruns_executed=0,
                        rerun_cost_seconds=0.0,
                        rerun_outcomes=(False,),
                        evidence_reasons=(
                            "Test served as a causal canary probe and flipped Fail->Pass on identical code",
                            "Initial failure preserved; classified as flaky_candidate (NOT confirmed benign)",
                        ),
                        missing_inputs=tuple(missing),
                        reliability_evidence_tier=rel.evidence_tier,
                        sole_coverer_warning=sole_warn,
                        sole_coverer_status=sole_status,
                        used_canary_probe=used_canary,
                        canary_test_name=canary_names_now[0] if canary_names_now else ctx.test_name,
                        canary_test_names=canary_names_now or (ctx.test_name,),
                        canary_cost_seconds=canary_cost_now,
                        suspected_env_outage=env_suspected,
                    )
                ),
                canary_cost_now,
            )

        # IMPORTANT: ambiguous or budget-blocked canary NEVER freezes subsequent failures!
        # Those failures continue through normal selective-rerun triage below with `suspected_env_outage` flagged.
        env_suspected_flag = (
            outage_state.outage_confirmed_active
            or outage_state.outage_ambiguous
            or outage_state.outage_budget_blocked
        )
        needs_rerun = (
            rel.p_flaky_mean >= cfg.rerun_p_flaky_threshold
            or rel.uncertainty_width >= cfg.rerun_uncertainty_threshold
            or ctx.is_sole_coverer is True
            or (outage_state.outage_confirmed_active and ctx.is_sole_coverer is True)
        )
        if not needs_rerun:
            base_reasons = [
                f"Low flaky prior ({rel.p_flaky_mean:.3f} < {cfg.rerun_p_flaky_threshold:.2f}) and narrow uncertainty ({rel.uncertainty_width:.3f} < {cfg.rerun_uncertainty_threshold:.2f})",
                "Reported directly as regression_associated without spending rerun budget",
            ]
            if outage_state.outage_ambiguous:
                base_reasons.append("Note: earlier burst canary was ambiguous (Fail->Pass); regression alert preserved")
            elif outage_state.outage_budget_blocked:
                base_reasons.append("Note: burst canary could not complete within rerun budget; regression alert preserved")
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
                        rerun_cost_seconds=0.0,
                        rerun_outcomes=(),
                        evidence_reasons=tuple(base_reasons),
                        missing_inputs=tuple(missing),
                        reliability_evidence_tier=rel.evidence_tier,
                        sole_coverer_warning=sole_warn,
                        sole_coverer_status=sole_status,
                        used_canary_probe=used_canary,
                        canary_test_name=canary_names_now[0] if canary_names_now else None,
                        canary_test_names=canary_names_now,
                        canary_cost_seconds=canary_cost_now,
                        suspected_env_outage=env_suspected_flag,
                    )
                ),
                canary_cost_now,
            )
    else:
        env_suspected_flag = False

    # Execute test's own reruns (strictly budget-bounded unless uncapped_reruns=True reference)
    outcomes, own_rerun_cost, exhausted = _execute_reruns(
        test_name=ctx.test_name,
        duration_seconds=ctx.duration_seconds,
        k_max=cfg.k_max_reruns,
        rerun_fn=rerun_fn,
        remaining_budget=remaining_rerun_budget,
        uncapped=cfg.uncapped_reruns,
    )
    if outcomes:
        outage_state.already_rerun_tests.add(ctx.test_name)
    total_spent_step = canary_cost_now + own_rerun_cost

    if not outcomes and exhausted:
        ex_reasons = [
            "rerun_budget_exhausted: insufficient remaining CI rerun budget",
            "Initial failure preserved and surfaced as inconclusive (never silently dropped)",
        ]
        if outage_state.outage_ambiguous:
            ex_reasons.append("Note: earlier burst canary was ambiguous (Fail->Pass)")
        elif outage_state.outage_budget_blocked:
            ex_reasons.append("Note: burst canary could not complete within rerun budget")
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
                    rerun_cost_seconds=0.0,
                    rerun_outcomes=(),
                    evidence_reasons=tuple(ex_reasons),
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                    sole_coverer_status=sole_status,
                    used_canary_probe=used_canary,
                    canary_test_name=canary_names_now[0] if canary_names_now else None,
                    canary_test_names=canary_names_now,
                    canary_cost_seconds=canary_cost_now,
                    suspected_env_outage=env_suspected_flag,
                )
            ),
            total_spent_step,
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
        if outage_state.outage_confirmed_active and ctx.is_sole_coverer is True:
            reasons_list.append(
                "sole_coverer_warning: retained as regression_associated despite confirmed burst outage"
            )
        elif outage_state.outage_ambiguous:
            reasons_list.append(
                "Note: earlier burst canary was ambiguous (Fail->Pass); deterministic Fail->Fail retained as regression_associated"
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
                    rerun_cost_seconds=own_rerun_cost,
                    rerun_outcomes=outcomes,
                    evidence_reasons=tuple(reasons_list),
                    missing_inputs=tuple(missing),
                    reliability_evidence_tier=rel.evidence_tier,
                    sole_coverer_warning=sole_warn,
                    sole_coverer_status=sole_status,
                    used_canary_probe=used_canary,
                    canary_test_name=canary_names_now[0] if canary_names_now else None,
                    canary_test_names=canary_names_now,
                    canary_cost_seconds=canary_cost_now,
                    suspected_env_outage=env_suspected_flag,
                )
            ),
            total_spent_step,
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
            "sole_coverer_warning: test is a static sole coverer of impacted code; manual review required"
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
                rerun_cost_seconds=own_rerun_cost,
                rerun_outcomes=outcomes,
                evidence_reasons=tuple(flip_reasons),
                missing_inputs=tuple(missing),
                reliability_evidence_tier=rel.evidence_tier,
                sole_coverer_warning=sole_warn,
                sole_coverer_status=sole_status,
                used_canary_probe=used_canary,
                canary_test_name=canary_names_now[0] if canary_names_now else None,
                canary_test_names=canary_names_now,
                canary_cost_seconds=canary_cost_now,
                suspected_env_outage=env_suspected_flag,
            )
        ),
        total_spent_step,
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
    sole_coverers: set[str] | None = None,
    estimators: dict[str, SequentialReliabilityEstimator] | None = None,
) -> dict[str, object]:
    """Simulate executing one build strictly causally within primary + rerun budgets.

    `sole_coverers=None` means static/coverage sole-coverer mapping is unavailable
    (`is_sole_coverer=None` / `"unknown"`). Never pass oracle fault-trigger identities.
    """
    executed_tests: list[str] = []
    decisions: list[TriageDecision] = []
    outage_state = CausalOutageState()

    primary_spent = 0.0
    own_rerun_spent = 0.0
    canary_spent = 0.0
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
        is_sole: bool | None = None if sole_coverers is None else (tname in sole_coverers)
        ctx = FailureContext(
            test_name=tname,
            duration_seconds=dur,
            is_changed_code_coverer=(tname in changed_coverers),
            is_sole_coverer=is_sole,
            reliability=reliability_by_test[tname],
            observed_executed_so_far=obs_exec,
            observed_failures_so_far=obs_fail,
        )
        rem_rerun = max(0.0, rerun_budget_seconds - (own_rerun_spent + canary_spent))
        dec, _step_cost = triage_single_failure(
            ctx=ctx,
            cfg=cfg,
            rerun_fn=rerun_fn,
            remaining_rerun_budget=rem_rerun,
            outage_state=outage_state,
            estimator=est,
            estimators_by_test=estimators,
        )
        decisions.append(dec)
        own_rerun_spent += dec.rerun_cost_seconds
        canary_spent += dec.canary_cost_seconds
        total_reruns += dec.num_reruns_executed + len(dec.canary_test_names)

    total_rerun_spent = own_rerun_spent + canary_spent
    return {
        "executed_tests": executed_tests,
        "decisions": decisions,
        "primary_cost_seconds": primary_spent,
        "own_rerun_cost_seconds": own_rerun_spent,
        "canary_cost_seconds": canary_spent,
        "rerun_cost_seconds": total_rerun_spent,
        "total_cost_seconds": primary_spent + total_rerun_spent,
        "num_reruns": total_reruns,
        "canary_probed": outage_state.canary_probed,
        "canary_test_name": outage_state.canary_test_name,
        "canary_test_names": outage_state.canary_test_names,
        "canary_events": outage_state.canary_events,
        "outage_confirmed": outage_state.outage_confirmed_active,
        "outage_ambiguous": outage_state.outage_ambiguous,
        "outage_budget_blocked": outage_state.outage_budget_blocked,
    }
