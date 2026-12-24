"""Typed data contracts for CodeGuard AI repository analysis."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DiffHunk:
    """Represents one unified diff hunk in 1-based line coordinates."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    added_lines: tuple[str, ...] = ()
    deleted_lines: tuple[str, ...] = ()

    @property
    def new_line_range(self) -> tuple[int, int] | None:
        """Inclusive 1-based line range in the post-change file, or None if pure deletion."""
        if self.new_count <= 0:
            return None
        return (self.new_start, self.new_start + self.new_count - 1)

    @property
    def old_line_range(self) -> tuple[int, int] | None:
        """Inclusive 1-based line range in the pre-change file, or None if pure insertion."""
        if self.old_count <= 0:
            return None
        return (self.old_start, self.old_start + self.old_count - 1)


@dataclass(frozen=True)
class ChangedFile:
    """Represents a single changed file extracted from a Git diff."""

    path: str
    old_path: str | None
    change_type: str  # "A", "M", "D", "R"
    additions: int
    deletions: int
    hunks: tuple[DiffHunk, ...] = ()
    is_binary: bool = False

    @property
    def is_java(self) -> bool:
        """Whether the file path ends with .java."""
        return self.path.endswith(".java") or (
            self.old_path is not None and self.old_path.endswith(".java")
        )


@dataclass(frozen=True)
class JavaMethod:
    """Metadata and static call features for a Java method or constructor."""

    name: str
    class_name: str
    qualified_name: str
    start_line: int
    end_line: int
    is_constructor: bool = False
    is_test: bool = False
    annotations: tuple[str, ...] = ()
    parameters_count: int = 0
    cyclomatic_complexity: int = 1
    calls: tuple[str, ...] = ()
    referenced_types: tuple[str, ...] = ()
    instantiated_types: tuple[str, ...] = ()
    generic_arg_types: tuple[str, ...] = ()
    parameter_types: tuple[str, ...] = ()
    return_type: str | None = None
    thrown_types: tuple[str, ...] = ()
    is_override: bool = False
    signature: str = ""

    @property
    def signature_key(self) -> str:
        """Overload-safe identifier (`pkg.Class.method(Type1,Type2)`)."""
        if self.signature:
            cls_qname = self.qualified_name.rsplit(".", 1)[0]
            return f"{cls_qname}.{self.signature}"
        return self.qualified_name


@dataclass(frozen=True)
class JavaClass:
    """Metadata for a Java class, interface, enum, or record declaration."""

    name: str
    qualified_name: str
    package: str
    kind: str  # "class", "interface", "enum", "record"
    start_line: int
    end_line: int
    superclass: str | None = None
    interfaces: tuple[str, ...] = ()
    extended_interfaces: tuple[str, ...] = ()
    is_test_class: bool = False
    methods: tuple[JavaMethod, ...] = ()
    field_types: tuple[str, ...] = ()
    field_type_map: tuple[tuple[str, str], ...] = ()
    generic_arg_types: tuple[str, ...] = ()
    annotations: tuple[str, ...] = ()
    annotation_class_literals: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class JavaFileInfo:
    """Parsed structure of a single Java source file."""

    file_path: str
    package: str
    imports: tuple[str, ...] = ()
    classes: tuple[JavaClass, ...] = ()
    has_parse_errors: bool = False


@dataclass(frozen=True)
class ChangedMethodRecord:
    """A Java method or constructor touched by a diff hunk."""

    file_path: str
    qualified_name: str
    class_name: str
    method_name: str
    change_reason: str  # "modified", "added", "deleted"
    overlapping_added_lines: int = 0
    overlapping_deleted_lines: int = 0
    cyclomatic_complexity: int = 1
    signature: str = ""

    @property
    def signature_key(self) -> str:
        """Overload-safe identifier (`pkg.Class.method(Type1,Type2)`)."""
        if self.signature:
            cls_qname = self.qualified_name.rsplit(".", 1)[0]
            return f"{cls_qname}.{self.signature}"
        return self.qualified_name


@dataclass(frozen=True)
class TestCaseRecord:
    """Discovered test method and optional JUnit/Surefire execution stats."""

    __test__ = False

    qualified_name: str
    file_path: str
    class_name: str
    method_name: str
    package: str
    is_test_annotation: bool
    duration_seconds: float | None = None
    status: str | None = None  # "passed", "failed", "error", "skipped", None
    calls: tuple[str, ...] = ()
    referenced_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class TestRelevanceScore:
    """Ranked relevance assessment for a candidate test relative to a code change."""

    __test__ = False

    test_name: str
    file_path: str
    relevance_score: float
    static_score: float
    jacoco_score: float | None
    graph_distance: int | None
    coverage_available: bool
    duration_seconds: float | None = None
    matched_changed_methods: tuple[str, ...] = ()
    matched_changed_classes: tuple[str, ...] = ()
    evidence_reasons: tuple[str, ...] = field(default_factory=tuple)
