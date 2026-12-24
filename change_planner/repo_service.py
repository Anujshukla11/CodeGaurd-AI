"""Repository scanning and architecture analysis service (Capability A).

Reuses `repository_analyzer.ast_parser.parse_java_source`,
`architecture_intelligence.graph_builder.build_architecture_graph`, and
`architecture_intelligence.graph_metrics.{compute_component_metrics, summarize_architecture_metrics}`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from architecture_intelligence.graph_builder import ArchitectureGraph, build_architecture_graph
from architecture_intelligence.graph_metrics import (
    ComponentMetrics,
    compute_component_metrics,
    summarize_architecture_metrics,
)
from repository_analyzer.ast_parser import parse_java_source
from repository_analyzer.models import JavaFileInfo

_IGNORED_DIRS = frozenset(
    {
        ".git",
        ".gradle",
        ".idea",
        ".mvn",
        ".vscode",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "out",
        "target",
    }
)


@dataclass(frozen=True)
class RepositoryAnalysis:
    """Complete static analysis snapshot of a Java repository."""

    repo_path: str
    repo_name: str
    is_git_repo: bool
    java_files_found: int
    parsed_files: tuple[JavaFileInfo, ...]
    class_to_file: dict[str, str]
    arch_graph: ArchitectureGraph
    component_metrics: dict[str, ComponentMetrics]
    summary: dict[str, object]
    warnings: tuple[str, ...] = ()
    parse_error_files: tuple[str, ...] = ()
    unreadable_files: tuple[str, ...] = ()


def _iter_java_files(root: Path) -> list[Path]:
    """Collect `.java` files deterministically while skipping build/VCS folders."""
    found: list[Path] = []
    stack: list[Path] = [root]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        dirs_to_push: list[Path] = []
        for entry in entries:
            if entry.is_dir():
                if entry.name not in _IGNORED_DIRS and not entry.is_symlink():
                    dirs_to_push.append(entry)
            elif entry.is_file() and entry.suffix == ".java":
                found.append(entry)
        # Push reversed so sorted traversal order stays deterministic
        stack.extend(reversed(dirs_to_push))
    return sorted(found, key=lambda p: p.relative_to(root).as_posix())


def _is_direct_git_repo(root: Path) -> bool:
    """Check if `root` itself is a Git repository (never search parent directories)."""
    try:
        Repo(root, search_parent_directories=False)
        return True
    except (InvalidGitRepositoryError, NoSuchPathError):
        return False


def analyze_repository(
    repo_path: str | Path,
    max_files: int = 2000,
    max_co_change_commits: int = 300,
    include_wildcard_imports: bool = False,
) -> RepositoryAnalysis:
    """Analyze a local Java repository and return its layered architecture snapshot.

    Uses repo-relative POSIX paths when calling `parse_java_source` so AST file paths
    align cleanly with Git history paths for optional co-change mining.
    """
    if max_files < 1:
        raise ValueError(f"max_files must be >= 1, got {max_files}")

    root = Path(repo_path).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Repository path does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Repository path is not a directory: {root}")

    java_files = _iter_java_files(root)
    if not java_files:
        raise ValueError(f"No Java (.java) source files found in repository: {root}")

    warnings: list[str] = []
    if len(java_files) > max_files:
        warnings.append(
            f"Repository contains {len(java_files)} Java files; analyzed the first {max_files} files only."
        )
        java_files = java_files[:max_files]

    parsed_files: list[JavaFileInfo] = []
    parse_error_files: list[str] = []
    unreadable_files: list[str] = []
    class_to_file: dict[str, str] = {}

    for abs_path in java_files:
        rel_posix = abs_path.relative_to(root).as_posix()
        try:
            raw = abs_path.read_bytes()
        except OSError as exc:
            unreadable_files.append(rel_posix)
            warnings.append(f"Could not read '{rel_posix}': {exc}")
            continue
        info = parse_java_source(raw, file_path=rel_posix)
        parsed_files.append(info)
        if info.has_parse_errors:
            parse_error_files.append(rel_posix)
        for cls in info.classes:
            class_to_file[cls.qualified_name] = rel_posix

    if not parsed_files:
        raise ValueError(f"No readable Java source files could be parsed in repository: {root}")

    if parse_error_files:
        warnings.append(
            f"{len(parse_error_files)} Java file(s) had AST syntax/parse errors; "
            "extracted symbols from those files may be incomplete."
        )

    is_git = _is_direct_git_repo(root)
    if not is_git:
        warnings.append(
            "Directory is not a Git repository; historical co-change evidence is unavailable."
        )

    arch_graph = build_architecture_graph(
        parsed_files=parsed_files,
        repo_path=root if is_git else None,
        cutoff_ts=None,
        include_wildcard_imports=include_wildcard_imports,
        max_co_change_commits=max_co_change_commits,
    )
    comp_metrics = compute_component_metrics(arch_graph)
    summary = summarize_architecture_metrics(arch_graph, comp_metrics)
    summary["java_files_parsed"] = len(parsed_files)
    summary["is_git_repo"] = is_git
    if summary.get("num_test_classes", 0) == 0:
        warnings.append(
            "No JUnit test classes were detected statically; test recommendations will be unavailable."
        )

    return RepositoryAnalysis(
        repo_path=str(root),
        repo_name=root.name or str(root),
        is_git_repo=is_git,
        java_files_found=len(java_files),
        parsed_files=tuple(parsed_files),
        class_to_file=class_to_file,
        arch_graph=arch_graph,
        component_metrics=comp_metrics,
        summary=summary,
        warnings=tuple(warnings),
        parse_error_files=tuple(parse_error_files),
        unreadable_files=tuple(unreadable_files),
    )

