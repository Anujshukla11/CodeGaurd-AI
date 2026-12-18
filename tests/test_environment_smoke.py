"""Environment smoke tests verifying core M1-M2 dependencies."""

import importlib
import tree_sitter
import tree_sitter_java


def test_core_packages_importable() -> None:
    """Ensure approved M1-M2 packages import without error."""
    for mod in ("git", "networkx", "numpy", "pandas", "pyarrow", "sklearn", "scipy", "yaml"):
        assert importlib.import_module(mod) is not None


def test_tree_sitter_java_parses_sample_class() -> None:
    """Verify tree-sitter-java parses a minimal Java class and method declaration."""
    java_lang = tree_sitter.Language(tree_sitter_java.language())
    parser = tree_sitter.Parser(java_lang)
    source = b"public class Sample { public int add(int a, int b) { return a + b; } }"
    tree = parser.parse(source)
    assert tree.root_node.type == "program"
    assert not tree.root_node.has_error
