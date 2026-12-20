# Testing Strategy & Verification Log

> **Status:** Smoke, `repository_analyzer/`, `ml/`, and `benchmark/flakeflagger/` test suites active.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 imports and `tree-sitter-java` parsing baseline (`2` tests).
2. **Repository Analyzer Tests (`repository_analyzer/tests/`):** Verifies diff parsing, AST/complexity/JUnit extraction, `NetworkX` graphs, Surefire/JaCoCo XML, and multi-commit Git analysis (`11` tests).
3. **ML & Calibration Tests (`ml/tests/`):** Verifies ECE/Brier/PR-AUC calculations, `GroupKFold` zero-project-overlap isolation, `NaN` imputation, Platt/Isotonic calibration, and `Q(t)` bundle outputs (`6` tests).
4. **Benchmark Adapter Tests (`benchmark/tests/`):** Verifies FlakeFlagger feature subsets, `test_results.csv` 1:1 join, and strict explicit `data_dir` errors (`2` tests).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-20
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`21 passed in 23.95s`** (0 warnings, 0 skipped)
- **Experiment Execution Verified:** `scripts/run_exp_q_001.py` completed 18 `GroupKFold` configurations on FlakeFlagger (`22,236` rows, `24` projects) and wrote `experiments/results/exp_q_001_results.json`.
