# Testing Strategy & Verification Log

> **Status:** All M2 core suites active across `tests/`, `repository_analyzer/`, `ml/`, and `benchmark/`.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 imports and `tree-sitter-java` baseline (`2` tests).
2. **Repository Analyzer Tests (`repository_analyzer/tests/`):** Verifies diff parsing, AST/complexity/JUnit extraction, `NetworkX` graphs, Surefire/JaCoCo XML, and multi-commit Git analysis (`11` tests).
3. **ML Tests (`ml/tests/`):** Verifies ECE/Brier/PR-AUC (`3`), `GroupKFold` reliability & calibration (`3`), diff/chronological change-risk & zero-leakage guarantees (`3`), and ranking heuristics/`dampened_joint`/learned ranker (`2`).
4. **Benchmark & Evaluation Tests (`benchmark/tests/`):** Verifies FlakeFlagger loader (`2`), Defects4J metadata loader (`2`), prioritization/budget metrics + controlled simulator (`3`), and SZZ blame/pre-fix AST candidate extraction (`2`).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-20 (after final `ml/test_ranking/ranker.py` & `szz_and_analyzer.py` edits)
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`33 passed in 24.71s`** (0 failures, 0 skipped across all 4 test packages).
