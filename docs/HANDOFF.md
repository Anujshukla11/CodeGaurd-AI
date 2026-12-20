# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Milestone **M2 IN PROGRESS** (`T-007` and `T-008a` completed; awaiting Colab Defects4J exports for `T-008b`).

## 2. Completed Work
- **M1 (`T-001`–`T-006`):** Scaffold, MIT `LICENSE`, `D-000`–`D-004`, literature review, dataset inspection, `EXPERIMENTS.md`, external `.venv`, Colab notebook.
- **M2 (`T-007`):** Full `repository_analyzer/` package (`11` tests passing).
- **M2 (`T-008a`):** `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/`, `DATA_DICTIONARY.md`, and `EXP-Q-001` baseline logged in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).

- **M2 (`T-008b` Stage 1):** Unpacked all `17` Defects4J metadata CSVs (`854` bugs) + `pilot_summary.parquet` into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`, implemented `benchmark/defects4j/loader.py` + tests, and created `benchmark/colab/defects4j_trace_extractor.ipynb` (verified against `Project.pm`/`Utils.pm` `D4J_DEBUG=1`).

## 3. Current Task & Exact Status
- **Active (`T-008b` Stage 2):** User to run `benchmark/colab/defects4j_trace_extractor.ipynb` in Colab (using already-initialized `/content/defects4j` if session is still alive) to export `Csv`/`Codec`/`Time`/`Cli`/`Lang` bug traces, fixing commit diffs, pre-fix test checks, and Ant JUnit test durations `D(t)`.

## 4. Important Files & Locations
- Local FlakeFlagger CSVs: `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger\{processed_data.csv,test_results.csv,test_features.csv,Project_Info.csv}`
- Experiment results: `experiments/results/exp_q_001_results.json`
- External venv: `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv`

## 5. Verification & Test Results
- `& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v` $\rightarrow$ **`21 passed in 23.95s`**.
- `EXP-Q-001`: 18 runs succeeded (`FoldMean PR-AUC = 0.1430` best on `full` vs. `0.0405` dummy; `FoldMean Brier = 0.0383`, `ECE = 0.0356`).

## 6. Constraints (Do Not Change Without Approval)
- Keep `.venv` and `DATA_DIR` outside OneDrive; never download FlakeFlagger `.tgz` logs.
- Use `processed_data.csv` (811 flaky) rather than Zenodo `test_features.csv`'s `flaky` column (which only marks 205 IDFlakies/DeFlaker labels).
- Report per-fold mean metrics alongside pooled OOF metrics on `GroupKFold` due to heterogeneous project base rates.

## 7. Recommended Next Action
Once user supplies the Colab Defects4J pilot files (`T-008b`), build `benchmark/defects4j/` and run initial Change-Risk (`EXP-R`) and Test-Prioritisation (`EXP-P`) baselines; optionally check if `LightGBM` improves `EXP-Q` in `T-009`.
