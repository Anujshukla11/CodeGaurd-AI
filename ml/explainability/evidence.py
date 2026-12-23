"""Structured evidence explanations derived directly from actual signals (`D-007`).

Guarantees:
- Zero dependency on external LLMs.
- Reports exact underlying numeric signals, provenance, credible intervals, and
  missing inputs instead of restating bare prediction labels.
- Never presents probabilistic classifications as definitive root causes.
"""

from __future__ import annotations

from dataclasses import dataclass

from ml.failure_analysis.triage import TriageDecision
from ml.test_reliability.sequential import ReliabilityEstimate


@dataclass(frozen=True)
class ExplanationRecord:
    """Structured explanation bundle consumable by CLI, FastAPI, UI, or optional LLM adapter."""

    subject: str
    decision_label: str
    confidence: float | None
    signal_breakdown: dict[str, object]
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    uncertainty_note: str


def explain_triage_decision(
    decision: TriageDecision,
    reliability: ReliabilityEstimate,
) -> ExplanationRecord:
    """Build a truthful explanation strictly from `TriageDecision` and `ReliabilityEstimate`."""
    signals: dict[str, object] = {
        "p_flaky_mean": round(reliability.p_flaky_mean, 4),
        "q_reliability_mean": round(reliability.q_reliability_mean, 4),
        "q_ci_low": round(reliability.q_ci_low, 4),
        "q_ci_high": round(reliability.q_ci_high, 4),
        "uncertainty_width": round(reliability.uncertainty_width, 4),
        "ci_level": reliability.ci_level,
        "evidence_tier": reliability.evidence_tier,
        "n_prior_observations": reliability.n_observations,
        "n_prior_deterministic_fails": reliability.n_deterministic_fail_events,
        "num_reruns_executed": decision.num_reruns_executed,
        "rerun_cost_seconds": round(decision.rerun_cost_seconds, 4),
        "rerun_outcomes_failed": list(decision.rerun_outcomes),
        "initial_failure_recorded": decision.initial_failure_recorded,
        "sole_coverer_warning": decision.sole_coverer_warning,
        "sole_coverer_status": decision.sole_coverer_status,
        "used_canary_probe": decision.used_canary_probe,
        "canary_test_name": decision.canary_test_name,
        "canary_test_names": list(decision.canary_test_names),
        "canary_cost_seconds": round(decision.canary_cost_seconds, 4),
        "suspected_env_outage": decision.suspected_env_outage,
    }
    if reliability.runtime_mean is not None:
        signals["runtime_mean_seconds"] = reliability.runtime_mean
    if reliability.runtime_std is not None:
        signals["runtime_std_seconds"] = reliability.runtime_std

    if decision.classification == "flaky_candidate":
        note = (
            "Probabilistic flaky-test candidate only — NOT confirmed benign. "
            "Initial failure remains recorded for developer review."
        )
    elif decision.classification == "regression_associated":
        note = (
            "Associated with the current code change based on available evidence — "
            "NOT definitive proof of root cause."
        )
    elif decision.classification == "environment_related":
        note = (
            "Suspected correlated environment/infrastructure outage from causal burst evidence — "
            "verify CI infrastructure health and review retained failure."
        )
    else:
        note = (
            "Insufficient evidence or budget to classify reliably; manual review or rerun recommended."
        )

    return ExplanationRecord(
        subject=decision.test_name,
        decision_label=decision.classification,
        confidence=decision.confidence,
        signal_breakdown=signals,
        evidence_reasons=decision.evidence_reasons,
        missing_inputs=decision.missing_inputs,
        uncertainty_note=note,
    )


def explain_ranking_decision(
    test_name: str,
    rank: int,
    tier_label: str,
    relevance_score: float,
    provenance: str,
    duration_seconds: float,
    reliability: ReliabilityEstimate | None = None,
    missing_inputs: tuple[str, ...] = (),
) -> ExplanationRecord:
    """Build a structured explanation for why a test received its execution rank."""
    reasons = [
        f"Assigned rank #{rank} under tier '{tier_label}' (provenance={provenance})",
        f"Static relevance score={relevance_score:.3f}, estimated duration={duration_seconds:.3f}s",
    ]
    signals: dict[str, object] = {
        "rank": rank,
        "tier_label": tier_label,
        "provenance": provenance,
        "relevance_score": round(relevance_score, 4),
        "duration_seconds": round(duration_seconds, 4),
    }
    missing = list(missing_inputs)
    if reliability is not None:
        signals["q_reliability_mean"] = round(reliability.q_reliability_mean, 4)
        signals["uncertainty_width"] = round(reliability.uncertainty_width, 4)
        signals["evidence_tier"] = reliability.evidence_tier
        reasons.append(
            f"Reliability estimate Q={reliability.q_reliability_mean:.3f} "
            f"(CI [{reliability.q_ci_low:.3f}, {reliability.q_ci_high:.3f}], {reliability.evidence_tier})"
        )
    else:
        missing.append("reliability_history")

    return ExplanationRecord(
        subject=test_name,
        decision_label=f"rank_{rank}",
        confidence=None,
        signal_breakdown=signals,
        evidence_reasons=tuple(reasons),
        missing_inputs=tuple(sorted(set(missing))),
        uncertainty_note=(
            "Execution priority reflects structural/relevance evidence and cost estimate; "
            "a high-ranked test is not guaranteed to fail."
        ),
    )

