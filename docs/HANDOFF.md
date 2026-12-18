# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Milestone **M1 COMPLETED** $\rightarrow$ entering **M2 (Weeks 3–4: Repository Analysis & Baselines)**.

## 2. Completed Work
- `T-001`–`T-006` completed: repo scaffold, MIT `LICENSE`, `D-000`–`D-004`, [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md), [DATASETS.md](DATASETS.md), [EXPERIMENTS.md](EXPERIMENTS.md), pinned M1–M2 dependencies, external `.venv` (`%LOCALAPPDATA%\codeguard-ai\venv`), smoke tests (`2 passed`), and Google Colab pilot extractor (`benchmark/colab/`).

## 3. Current Task & Exact Status
- **Ready to Start (M2):**
  - `T-007`: Implement `repository_analyzer/` (`git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, plus `tests/`).
  - `T-008`: Download FlakeFlagger summary CSVs (`9.91 MB`) to `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger` for local `EXP-Q` baseline, while user runs `benchmark/colab/defects4j_pilot_colab.ipynb` in Colab.
- **Implementation Status:** Environment smoke tests exist; application modules (`repository_analyzer/`, `ml/`, `backend/`, `frontend/`) have not started yet.

## 4. Important Files & Locations
- Repo root: `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`
- External venv: `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv`
- External data dir: `C:\Users\Jayendra\AppData\Local\codeguard-ai\data`
- Key docs: [EXPERIMENTS.md](EXPERIMENTS.md), [DATASETS.md](DATASETS.md), [SETUP_GUIDE.md](SETUP_GUIDE.md), [TASKS.md](TASKS.md)
- Colab bridge: [defects4j_pilot_colab.ipynb](../benchmark/colab/defects4j_pilot_colab.ipynb)

## 5. Relevant Architectural Decisions
- **D-001:** Hybrid Local Windows + Google Colab (Defects4J v3.0.1 runs in Colab, exports compact CSV/Parquet via Google Drive).
- **D-002:** Two-tier `tree-sitter-java` static core + optional JaCoCo/Surefire XML ingestion.
- **D-003:** Decoupled evaluation + labeled `[SIMULATED JOINT]` benchmark.
- **D-004:** Repo in OneDrive, `.venv` and `DATA_DIR` outside OneDrive, MIT License.

## 6. Commands Executed & Test Results
- `uv venv` + `uv pip install` for 28 M1–M2 packages (`5.20 GB` remaining free on `C:`).
- `& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v` $\rightarrow$ `2 passed in 2.79s`.
- Verified `d4j-query`, `Query.pm`, and `Constants.pm` in `rjust/defects4j v3.0.1`.

## 7. Known Issues & Constraints
- `5.20 GB` free on `C:`: never download FlakeFlagger `.tgz` files or create `.venv` inside OneDrive.
- `benchmark/colab/defects4j_pilot_colab.ipynb` has been JSON- and field-verified, but **not yet executed live in Google Colab**.

## 8. Recommended Next Action
Begin **M2** in parallel across the fast path:
1. Design and implement `repository_analyzer/` (`T-007`) locally in Python (`git_diff.py` $\rightarrow$ `ast_parser.py` $\rightarrow$ `dependency_graph.py` $\rightarrow$ `test_mapper.py` + unit tests).
2. Run `benchmark/colab/defects4j_pilot_colab.ipynb` in Google Colab in parallel while we also build the local FlakeFlagger `EXP-Q` baseline (`T-008`).
