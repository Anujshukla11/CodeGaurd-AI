"""CodeGuard AI Architecture Intelligence package (`D-005`, `D-010`).

Builds layered Java architecture graphs on top of `repository_analyzer` canonical
entities, computes justified structural/coupling/cohesion metrics, performs
provenance-aware configurable-hop change-impact analysis, and reports three
strictly distinct risk assessments (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`).
"""

from architecture_intelligence.graph_builder import (
    ArchitectureGraph,
    build_architecture_graph,
    build_method_call_graph,
    build_package_graph,
    mine_co_change_graph,
)
from architecture_intelligence.graph_metrics import (
    ComponentMetrics,
    compute_component_metrics,
    summarize_architecture_metrics,
)
from architecture_intelligence.impact_and_risk import (
    ChangeRisk,
    CoChangeCandidate,
    ComponentRisk,
    ImpactNode,
    ImpactReport,
    PropagationRisk,
    analyze_change_impact,
    estimate_change_risk,
    estimate_component_risk,
    estimate_propagation_risk,
)

__all__ = [
    "ArchitectureGraph",
    "ChangeRisk",
    "CoChangeCandidate",
    "ComponentMetrics",
    "ComponentRisk",
    "ImpactNode",
    "ImpactReport",
    "PropagationRisk",
    "analyze_change_impact",
    "build_architecture_graph",
    "build_method_call_graph",
    "build_package_graph",
    "compute_component_metrics",
    "estimate_change_risk",
    "estimate_component_risk",
    "estimate_propagation_risk",
    "mine_co_change_graph",
    "summarize_architecture_metrics",
]

