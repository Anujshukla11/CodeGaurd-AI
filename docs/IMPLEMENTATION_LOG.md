# Implementation Log

This document records verified engineering implementation work, tests run, and technical notes per module.

## 2026-12-20 — `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/` & `EXP-Q-001` (`T-008a`)

- **Implemented Files:**
  - `ml/common/metrics.py`: Fixed-width reliability bins, ECE, Brier score, PR-AUC, ROC-AUC, and OOF F1 threshold tuning.
  - `benchmark/flakeflagger/loader.py`: Strict `data_dir` / `DATA_DIR` FlakeFlagger loader (`processed_data.csv`, `22,236` tests, `24` projects, `811` flaky tests) with 1:1 `test_results.csv` join (`empirical_pass_rate`), supporting `full` (23 features), `static` (11), and `static_plus_churn` (19).
  - `ml/test_reliability/pipeline.py`: Leak-free 5-fold `GroupKFold` trainer & Platt/Isotonic calibrator (`ReliabilityModelBundle` returning `Q(t) = 1 - P(flaky)`), using median imputation + missingness indicators inside pipeline and lightweight 1D OOF inner calibration for threshold selection.
  - `experiments/configurations/exp_q_001.yaml`, `scripts/run_exp_q_001.py`, `experiments/results/exp_q_001_results.json`: Reproducible `EXP-Q-001` benchmark runner & results.
  - `benchmark/colab/defects4j_pilot_colab.ipynb`: Fixed Java 11 `PATH` ordering (`update-alternatives` + `/usr/lib/jvm/java-11-openjdk-amd64/bin` prepended) after live Colab test feedback.
- **Verification:**
  - `pytest -v`: **`21 passed in 23.95s`**.
  - `run_exp_q_001.py`: 18 configurations completed (`FoldMean PR-AUC` up to `0.1430` vs. `0.0405` dummy; `Brier` improved to `0.0383`, `ECE` `0.0356`).

---

## 2026-12-18 — Component 1: `repository_analyzer/` (`T-007`)

- Implemented `models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, and 11 unit/integration tests (`13 passed in 4.75s`, `b7d6355`).

---

## 2026-12-18 — Initial Project Scaffold

- Project root setup, Git initialization, root configuration templates, and `docs/` project memory system.
