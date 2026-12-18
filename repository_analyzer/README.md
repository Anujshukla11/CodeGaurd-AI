# `repository_analyzer/`

**Status:** IMPLEMENTED (`T-007`, 2026-12-18) — 11 module tests passing.

Implemented modules:
- `models.py` — Typed immutable contracts (`ChangedFile`, `JavaFileInfo`, `JavaMethod`, `ChangedMethodRecord`, `TestCaseRecord`, `TestRelevanceScore`)
- `git_diff.py` — Unified diff parser, commit/ref diff extraction (`GitPython`), and leak-safe `get_commit_history_before`
- `ast_parser.py` — `tree-sitter-java` AST extraction (classes, nested types, JUnit 3/4/5 test detection, cyclomatic complexity proxy, call & type references) and hunk-to-method mapping
- `dependency_graph.py` — `NetworkX` directed class dependency graph and reverse-impact hop distances
- `test_mapper.py` — Two-tier hybrid test mapper (`D-002`) combining static AST/graph relevance with optional Surefire & JaCoCo XML parsers
- `tests/` — Unit and Git-repo integration tests
