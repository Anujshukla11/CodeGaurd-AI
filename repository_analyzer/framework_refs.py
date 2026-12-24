"""Isolated framework-specific test-annotation reference extraction.

Keeps framework rules out of the general Java AST parser (`ast_parser.py`).
Only inspects compile-time `Foo.class` literals captured on test classes for
explicitly allow-listed Spring test annotations; `exclude*` attributes and
arbitrary custom annotations are always ignored.
"""

from __future__ import annotations

from repository_analyzer.models import JavaClass

_SPRING_TEST_ANNOTATIONS = frozenset(
    {
        "ContextConfiguration",
        "DataJpaTest",
        "Import",
        "JsonTest",
        "SpringBootTest",
        "WebFluxTest",
        "WebMvcTest",
    }
)
_ALLOWED_DIRECT_ATTRS = frozenset({"", "value", "controllers", "classes"})
_ALLOWED_FILTER_VALUE_ATTRS = frozenset({"value", "classes"})


def _is_non_spring_explicit_import(ann_name: str, file_imports: tuple[str, ...]) -> bool:
    """Return True if `file_imports` explicitly imports `ann_name` from a non-Spring package."""
    simple = ann_name.rsplit(".", 1)[-1]
    for imp in file_imports:
        if imp.endswith(".*"):
            continue
        if imp.rsplit(".", 1)[-1] == simple:
            return not imp.startswith("org.springframework.")
    return False


def _is_allowed_attr_path(attr_path: str) -> bool:
    if not attr_path:
        return True
    parts = attr_path.split(".")
    if any(part.lower().startswith("exclude") for part in parts):
        return False
    if len(parts) == 1:
        return parts[0] in _ALLOWED_DIRECT_ATTRS
    # Nested filter annotation such as `includeFilters.ComponentScan.Filter.value`
    return (
        parts[0] == "includeFilters"
        and parts[-1] in _ALLOWED_FILTER_VALUE_ATTRS
    )


def extract_spring_test_annotation_targets(
    cls: JavaClass,
    file_imports: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Return deduplicated target type names from allow-listed Spring test annotations."""
    if not cls.is_test_class or not cls.annotation_class_literals:
        return ()

    targets: list[str] = []
    seen: set[str] = set()
    for ann_name, attr_path, type_name in cls.annotation_class_literals:
        simple_ann = ann_name.rsplit(".", 1)[-1]
        if simple_ann not in _SPRING_TEST_ANNOTATIONS:
            continue
        if ann_name.startswith("org.springframework."):
            pass
        elif "." in ann_name:
            # Explicitly qualified non-Spring annotation
            continue
        elif _is_non_spring_explicit_import(ann_name, file_imports):
            continue
        if not _is_allowed_attr_path(attr_path):
            continue
        if type_name and type_name not in seen:
            seen.add(type_name)
            targets.append(type_name)

    return tuple(targets)

