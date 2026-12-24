"""CodeGuard AI deterministic repository analysis and planned-change impact planner (M1).

Works 100% offline with zero LLM/API dependencies by reusing:
- `repository_analyzer` (tree-sitter-java AST parsing & dependency extraction)
- `architecture_intelligence` (layered graphs, metrics, hop-based impact & 3 distinct risks)
- `ml/test_ranking/two_stage.py` (provenance-tiered test prioritization)
- `ml/explainability/evidence.py` (structured explanation records)
"""

from change_planner.matcher import MatchCandidate, MatchResult, match_planned_change
from change_planner.planner import (
    ChangeImpactPlan,
    CoChangeItem,
    ImpactedItem,
    TargetDetail,
    TestRecommendation,
    plan_change_impact,
)
from change_planner.repo_service import RepositoryAnalysis, analyze_repository
from change_planner.report import plan_to_dict, render_markdown_report

__all__ = [
    "ChangeImpactPlan",
    "CoChangeItem",
    "ImpactedItem",
    "MatchCandidate",
    "MatchResult",
    "RepositoryAnalysis",
    "TargetDetail",
    "TestRecommendation",
    "analyze_repository",
    "match_planned_change",
    "plan_change_impact",
    "plan_to_dict",
    "render_markdown_report",
]

