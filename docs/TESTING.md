# Testing Strategy & Verification Log

> **Status:** All M2 core suites active across `tests/`, `repository_analyzer/`, `ml/`, and `benchmark/`.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 imports and `tree-sitter-java` baseline (`2` tests).
2. **Repository Analyzer Tests (`repository_analyzer/tests/`):** Verifies diff parsing (`4`), AST/complexity/JUnit/fields/overloads/`@Override` (`5`), `NetworkX` typed contract edges/provenance/no-wildcard-clique, Surefire/JaCoCo XML, and multi-commit Git analysis (`4`).
3. **ML Tests (`ml/tests/`):** Verifies ECE/Brier/PR-AUC (`3`), `GroupKFold` reliability & calibration (`3`), diff/chronological change-risk & zero-leakage guarantees (`3`), and ranking heuristics/`dampened_joint`/learned ranker (`2`).
4. **Benchmark & Evaluation Tests (`benchmark/tests/`):** Verifies FlakeFlagger loader (`2`), Defects4J metadata loader (`2`), prioritization/budget metrics + controlled simulator (`3`), and SZZ blame/pre-fix AST candidate extraction (`2`).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-21 (after `T-016` `repository_analyzer/` upgrades)
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`35 passed in 25.56s`** (0 failures, 0 skipped across all 4 test packages).
