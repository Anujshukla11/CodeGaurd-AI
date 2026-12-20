# Progress Log

Chronological development history across meaningful work sessions.

---

## Session 7 — 2026-12-20

- **Objective:** Implement `benchmark/evaluation/`, `ml/change_risk/`, and `ml/test_ranking/` locally in parallel while user runs Cell 4 of `defects4j_trace_extractor.ipynb` in Colab.
- **Work Completed:**
  - Updated `defects4j_trace_extractor.ipynb` to be self-contained for fresh Colab runtimes.
  - Implemented `benchmark/evaluation/` (`ranking_metrics.py`, `flakiness_simulator.py`), `ml/change_risk/` (`features.py`, `pipeline.py`), and `ml/test_ranking/` (`ranker.py`), plus 8 unit tests.
  - Synchronized module and project-memory documentation.
- **Next Actions:** Ingest user's exported Colab `traces/*.parquet` files and execute `EXP-R` (Change Risk) and `EXP-P` (Prioritisation & Ablations).

---

## Session 6 — 2026-12-20

- **Objective:** Unpack user's Colab Defects4J exports (`854` metadata rows + `pilot_summary.parquet`), implement `benchmark/defects4j/`, and prepare the Phase-2 trace/duration extractor.
- **Work Completed:**
  - Unpacked all 17 `*_bugs.csv` (`854` rows, 0 nulls) and `pilot_summary.parquet` (`Lang` bugs 1, 3, 4) into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
  - Verified Defects4J `v3.0.1` `Project.pm` and `Utils.pm` (`D4J_DEBUG=1` required to print Ant JUnit timing logs; `bug.id` ordered newest-to-oldest).
  - Implemented `benchmark/defects4j/loader.py`, `benchmark/tests/test_defects4j_loader.py`, and `benchmark/colab/defects4j_trace_extractor.ipynb`.
  - Updated `DATA_DICTIONARY.md`, `MODULE_STATUS.md`, `PROJECT_STATUS.md`, `IMPLEMENTATION_LOG.md`, `TESTING.md`, `HANDOFF.md`, `NEXT_STEPS.md`, and `CHANGELOG.md`.

---

## Session 5 — 2026-12-20

- **Objective:** Fix the Colab Java 11 `PATH` error, inspect FlakeFlagger CSVs, implement `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/`, and run `EXP-Q-001` (`T-008a`).
- **Work Completed:**
  - Diagnosed Colab error (`Java 11 is required!`) against `rjust/defects4j v3.0.1` (`Constants.pm` line 230 checks `java -version` from `PATH`); updated `defects4j_pilot_colab.ipynb` to set Java 11 via `update-alternatives` and prepend `$JAVA_HOME/bin` to `PATH`.
  - Downloaded & MD5-verified Zenodo `4450723` summary CSVs (`Project_Info.csv`, `test_results.csv`, `test_features.csv`) plus official `AlshammariA/FlakeFlagger` `processed_data.csv` (`22,236` tests, `24` projects, `811` flaky tests) into `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger\`.
  - Discovered Zenodo `test_features.csv` `flaky` column only marks 205 `IDFlakies`/`DeFlaker` tests whereas `processed_data.csv` + `test_results.csv` contain all `811` rerun-verified flaky tests (`810/811` exact join match across all `24` projects).
  - Implemented `ml/common/metrics.py`, `benchmark/flakeflagger/loader.py`, `ml/test_reliability/pipeline.py`, `scripts/run_exp_q_001.py`, `experiments/configurations/exp_q_001.yaml`, and 8 new unit tests (`ml/tests/` & `benchmark/tests/`).
  - Executed `EXP-Q-001` (18 configurations across `full` & `static` feature sets) and updated `DATA_DICTIONARY.md`, `EXPERIMENT_LOG.md`, `MODULE_STATUS.md`, `TESTING.md`, `IMPLEMENTATION_LOG.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`, `HANDOFF.md`, `NEXT_STEPS.md`.
- **Tests and Checks Performed:**
  - `pytest -v` in `%LOCALAPPDATA%\codeguard-ai\venv`: **`21 passed in 23.95s`**.
  - `run_exp_q_001.py`: 18 runs succeeded (`FoldMean PR-AUC = 0.1430` best vs. `0.0405` dummy; `FoldMean Brier = 0.0383`, `ECE = 0.0356`).
- **Next Actions:** Integrate user's Colab Defects4J pilot exports (`T-008b`) into `benchmark/defects4j/` and begin `EXP-R` Change-Risk baseline (`T-009`).

---

## Session 4 — 2026-12-18

- Implemented Component 1 (`repository_analyzer/`, `T-007`) and 11 tests (`13 passed in 4.75s`, `b7d6355`).

---

## Sessions 1–3 — 2026-12-18

- Completed Milestone M1 (`T-001`–`T-006`): repo scaffold, `D-000`–`D-004`, literature review, dataset inspection, `EXPERIMENTS.md`, external `.venv`, and Colab bridge.
