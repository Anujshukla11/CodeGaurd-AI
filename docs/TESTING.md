# Testing Strategy & Verification Log

> **Status:** Initial environment smoke test suite active (`tests/test_environment_smoke.py`). Feature module test suites will be added as each module is built.

## Testing Layers

1. **Smoke & Environment Tests:** `tests/test_environment_smoke.py` verifies M1–M2 package imports and `tree-sitter-java` parsing API compatibility.
2. **Unit Tests (Upcoming):** Per-module tests (`repository_analyzer/tests/`, `ml/`, `backend/tests/`).
3. **Integration & E2E Tests (Upcoming):** Cross-module tests in `tests/`.

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-18
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`2 passed in 2.79s`** (`test_core_packages_importable`, `test_tree_sitter_java_parses_sample_class`)
- **Scope:** Dependency imports and `tree-sitter-java` baseline parse check only (no domain modules implemented yet).
