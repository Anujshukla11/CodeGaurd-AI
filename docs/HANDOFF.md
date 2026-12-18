# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Milestone **M2 IN PROGRESS** (`T-007` completed; `T-008` in progress).

## 2. Completed Work
- **M1 (`T-001`–`T-006`):** Scaffold, MIT `LICENSE`, `D-000`–`D-004`, literature review, dataset inspection, `EXPERIMENTS.md`, external `.venv`, Colab notebook.
- **M2 (`T-007`):** Full `repository_analyzer/` package (`models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`) and 11 unit/integration tests.

## 3. Current Task & Exact Status
- **Active (`T-008`):**
  - `T-008a` (Local, ready now): Download FlakeFlagger summary CSVs (`9.91 MB`) into `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger` and implement + log the `EXP-Q` reliability baseline (`GroupKFold` by `project`).
  - `T-008b` (Colab, running with user): `benchmark/colab/defects4j_pilot_colab.ipynb` exporting Defects4J metadata CSVs + `pilot_summary.parquet` to `MyDrive/codeguard_data/defects4j/`.

## 4. Important Files & Locations
- Analyzer package: `repository_analyzer/` (`models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, `tests/`)
- External venv: `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv`
- External data dir: `C:\Users\Jayendra\AppData\Local\codeguard-ai\data`

## 5. Verification & Test Results
- `& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v` $\rightarrow$ **`13 passed in 4.89s`** (0 warnings, 0 skipped).

## 6. Constraints (Do Not Change Without Approval)
- Keep `.venv` and `DATA_DIR` outside OneDrive (`5.20 GB` free on `C:`); never download FlakeFlagger `.tgz` logs (`32.86 GB`).
- Never mix `EXP-Q`/`EXP-R`/`EXP-P-REAL` with `[SIMULATED JOINT]` runs (`D-003`).
- Commit only at meaningful progress milestones.

## 7. Recommended Next Action
Execute `T-008a` locally (FlakeFlagger `9.91 MB` ingestion + calibrated `GroupKFold` `EXP-Q` baseline) while the user finishes running `defects4j_pilot_colab.ipynb`, then integrate the Colab Defects4J exports once ready (`T-008b`).
