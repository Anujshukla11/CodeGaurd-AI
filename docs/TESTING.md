# Testing Strategy & Verification Log

> **Status:** All M2 core suites active across `tests/`, `repository_analyzer/`, `ml/`, and `benchmark/`.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 imports and `tree-sitter-java` baseline (`2` tests).
2. **Repository Analyzer Tests (`repository_analyzer/tests/`):** Verifies diff parsing, AST/complexity/JUnit extraction, `NetworkX` graphs, Surefire/JaCoCo XML, and multi-commit Git analysis (`11` tests).
3. **ML Tests (`ml/tests/`):** Verifies ECE/Brier/PR-AUC (`3`), `GroupKFold` reliability & calibration (`3`), diff/chronological change-risk & zero-leakage guarantees (`3`), and ranking heuristics/learned ranker (`2`).
4. **Benchmark & Evaluation Tests (`benchmark/tests/`):** Verifies FlakeFlagger loader (`2`), Defects4J metadata loader (`2`), and prioritization/budget metrics + controlled simulator (`3`).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-20
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`31 passed in 10.08s`** (0 warnings, 0 skipped across all 4 test packages).
