"""Deterministic, evidence-grounded explainability helpers (independent of LLMs, `D-007`)."""

from __future__ import annotations

from ml.explainability.evidence import (
    ExplanationRecord,
    explain_ranking_decision,
    explain_triage_decision,
)

__all__ = [
    "ExplanationRecord",
    "explain_ranking_decision",
    "explain_triage_decision",
]
