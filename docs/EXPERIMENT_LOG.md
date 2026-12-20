# Experiment Log

> Failed, inconclusive, and baseline runs are recorded here honestly without cherry-picking.

---

### EXP-Q-001: FlakeFlagger Test-Reliability Baseline (`Q(t)`) Under Strict Project-Held-Out `GroupKFold`
- **Date:** 2026-12-20
- **Hypothesis / RQ:** Baseline evaluation for `RQ1` / `RQ2` (`test_reliability` $Q(t)$): how well do static test smells/metrics vs. full static + dynamic + churn features predict test flakiness on **unseen projects**, and how does post-hoc probability calibration affect Brier score and ECE?
- **Dataset & Version:** `AlshammariA/FlakeFlagger` `processed_data.csv` (`22,236` rows, `24` Java projects, `811` flaky tests = `3.65%` positive rate), aligned 1:1 with Zenodo `4450723/test_results.csv`.
- **Split Strategy:** Strict 5-fold `GroupKFold` grouped by `project` (zero project overlap between train and test folds asserted programmatically). Inner 3-fold `GroupKFold` used exclusively on training folds for Platt/Isotonic calibration and F1 threshold tuning.
- **Feature Sets:**
  - `full`: `23` features (8 test smells, `testLength`, `numAsserts`, `num_third_party_libs`, `numCoveredLines`, `ExecutionTime`, `projectSourceLinesCovered`, `projectSourceClassesCovered`, 8 historical churn windows).
  - `static`: `11` pre-execution static features (test smells, `testLength`, `numAsserts`, `num_third_party_libs`).
- **Configuration & Artifact:** `experiments/configurations/exp_q_001.yaml`, `experiments/results/exp_q_001_results.json`.
- **Actual Results (5-Fold `GroupKFold` Mean Across Folds & Pooled OOF):**

| Feature Set | Model | Class Weight | Calibration | Fold Mean PR-AUC | Fold Mean ROC-AUC | Fold Mean Brier | Fold Mean ECE | Pooled F1@OOF |
|---|---|---|---|---:|---:|---:|---:|---:|
| `full` | `dummy_prior` | `None` | `none` | 0.0405 | 0.5000 | 0.0394 | 0.0326 | 0.0000 |
| `full` | `logistic_regression` | `None` | `none` | 0.0709 | 0.5272 | 0.1035 | 0.1186 | 0.1047 |
| `full` | `logistic_regression` | `balanced` | `sigmoid` | 0.1030 | 0.6246 | 0.0396 | **0.0320** | 0.0664 |
| `full` | `random_forest` | `None` | `none` | 0.1313 | **0.6728** | 0.0462 | 0.0605 | **0.1484** |
| `full` | `random_forest` | `balanced` | `sigmoid` | 0.1359 | 0.6693 | **0.0383** | 0.0356 | 0.0753 |
| `full` | `random_forest` | `balanced` | `isotonic` | **0.1430** | 0.6692 | 0.0387 | 0.0369 | 0.0895 |
| `full` | `hist_gbdt` | `None` | `none` | 0.1119 | 0.6380 | 0.0526 | 0.0597 | 0.1067 |
| `full` | `hist_gbdt` | `None` | `sigmoid` | 0.1013 | 0.6048 | 0.0389 | 0.0348 | 0.0486 |
| `full` | `hist_gbdt` | `None` | `isotonic` | 0.0689 | 0.5588 | 0.0392 | 0.0329 | 0.0460 |
| `static` | `logistic_regression` | `None` | `none` | 0.0704 | 0.6056 | 0.0421 | 0.0377 | **0.1288** |
| `static` | `logistic_regression` | `balanced` | `sigmoid` | **0.0942** | 0.6399 | **0.0390** | **0.0316** | 0.0417 |
| `static` | `random_forest` | `None` | `none` | 0.0681 | 0.5461 | 0.0413 | 0.0403 | 0.1095 |
| `static` | `random_forest` | `balanced` | `sigmoid` | 0.0653 | **0.6644** | 0.0393 | 0.0323 | 0.0704 |
| `static` | `hist_gbdt` | `None` | `none` | 0.0712 | 0.4997 | 0.0429 | 0.0450 | 0.0671 |

- **Interpretation & Key Findings:**
  1. **Cross-project generalisation is substantially harder than within-project CV:** Best unseen-project `FoldMean PR-AUC` reaches `0.1430` (`3.53x` above dummy baseline `0.0405`), confirming that predicting flakiness on completely unseen repositories remains noisy and requires probabilistic caution rather than hard binary blocking.
  2. **Calibration reduces overconfidence & Brier error:** Platt (`sigmoid`) and Isotonic calibration cut `LogisticRegression` Brier (`0.1035 -> 0.0396`) and `RandomForest` Brier (`0.0462 -> 0.0383`) and ECE (`0.0605 -> 0.0356`) cleanly.
  3. **Full vs. Static feature ablation:** Adding `ExecutionTime`, coverage footprint, and historical churn lifts best `FoldMean PR-AUC` from `0.0942` (`static`) to `0.1430` (`full`). Interestingly, on `static`-only features, regularized `LogisticRegression` outperforms uncalibrated tree models (`PR-AUC 0.0942` vs `0.0681`/`0.0712`).
  4. **Important methodological artifact observed:** Because FlakeFlagger projects vary wildly in flaky prevalence (e.g., `alluxio` `62%` vs. `assertj-core` `0.016%`), **pooling OOF predictions across `GroupKFold` folds** artificially depressed `Dummy ROC-AUC` to `0.2623` (vs. exact `0.5000` per-fold mean) and degraded cross-fold `F1@OOF` for calibrated models. Future `EXP-Q` iterations should evaluate **per-fold / per-project ranking metrics** and tune thresholds per prevalence regime or compare `LightGBM` + vocabulary features.
- **Limitations:** Snapshot-only features (no longitudinal per-commit history); `273` rows have `NaN` on AST/coverage metrics (imputed via fold median + indicator).
- **Reproduction Command:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_q_001.py
  ```
