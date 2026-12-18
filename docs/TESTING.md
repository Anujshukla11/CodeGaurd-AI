# Testing Strategy & Verification Log

> **Status:** Environment smoke tests and `repository_analyzer/` unit/integration test suite active.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 package imports and `tree-sitter-java` parsing baseline.
2. **Repository Analyzer Unit & Git Integration Tests (`repository_analyzer/tests/`):** Verifies unified diff parsing, root/ref commits, leak-safe history timestamps, `tree-sitter-java` AST/complexity/JUnit 3/4/5 detection, hunk-to-method mapping (modify/add/delete), `NetworkX` dependency graphs, Surefire & JaCoCo XML parsers, and end-to-end multi-commit analysis.
3. **ML, Backend & E2E Tests (Upcoming):** Added alongside each module (`T-008`+).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-18
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`13 passed in 4.89s`** (2 smoke tests + 11 `repository_analyzer` tests, 0 warnings, 0 skipped)
- **Scope:** Full `repository_analyzer/` static, AST, Git, Surefire/JaCoCo XML, and end-to-end test-mapping pipeline on synthetic/temp Git repositories. Real-world Defects4J project validation pending Colab extraction (`T-008`).
