"""CodeGuard AI Repository Analyzer package.

Provides Git diff extraction, tree-sitter-java AST & method-level change
analysis, NetworkX dependency graphs, and two-tier static/coverage test mapping.
"""

from repository_analyzer.ast_parser import (
    JavaAstParser,
    map_diff_to_methods,
    parse_java_file,
    parse_java_source,
)
from repository_analyzer.dependency_graph import (
    build_dependency_graph,
    compute_impact_distances,
    graph_stats,
)
from repository_analyzer.git_diff import (
    extract_commit_diff,
    extract_ref_diff,
    get_commit_history_before,
    parse_unified_diff,
)
from repository_analyzer.models import (
    ChangedFile,
    ChangedMethodRecord,
    DiffHunk,
    JavaClass,
    JavaFileInfo,
    JavaMethod,
    TestCaseRecord,
    TestRelevanceScore,
)
from repository_analyzer.test_mapper import (
    analyze_change_and_map_tests,
    discover_tests,
    map_tests_to_change,
    parse_jacoco_xml,
    parse_surefire_dir,
    parse_surefire_xml,
)

__all__ = [
    "ChangedFile",
    "ChangedMethodRecord",
    "DiffHunk",
    "JavaAstParser",
    "JavaClass",
    "JavaFileInfo",
    "JavaMethod",
    "TestCaseRecord",
    "TestRelevanceScore",
    "analyze_change_and_map_tests",
    "build_dependency_graph",
    "compute_impact_distances",
    "discover_tests",
    "extract_commit_diff",
    "extract_ref_diff",
    "get_commit_history_before",
    "graph_stats",
    "map_diff_to_methods",
    "map_tests_to_change",
    "parse_jacoco_xml",
    "parse_java_file",
    "parse_java_source",
    "parse_surefire_dir",
    "parse_surefire_xml",
    "parse_unified_diff",
]
