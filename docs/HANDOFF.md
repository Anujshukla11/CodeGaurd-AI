# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Milestone **M2 IN PROGRESS** (`T-007`, `T-008a`, `benchmark/evaluation/`, `ml/change_risk/`, `ml/test_ranking/` implemented locally; awaiting user's Colab Cell 4 trace exports).

## 2. Completed Work
- **M1 (`T-001`–`T-006`):** Scaffold, MIT `LICENSE`, `D-000`–`D-004`, docs, external `.venv`, Colab bridges.
- **M2 (`T-007`, `T-008a`):** `repository_analyzer/` (`11` tests) + `ml/common/` & `ml/test_reliability/` `EXP-Q-001` baseline (`FoldMean PR-AUC=0.1430`).
- **M2/M3 Core Code Ready:** `benchmark/defects4j/`, `benchmark/evaluation/` (`APFD`, `APFDc`, `Recall@Budget`, `TTFF`, `NDCG@K`, controlled flakiness simulator), `ml/change_risk/` (`features.py`, `pipeline.py`), and `ml/test_ranking/` (`ranker.py`).

## 3. Current Task & Exact Status
- **Active (`T-008b`):** User running Cell 4 of `benchmark/colab/defects4j_trace_extractor.ipynb` in Colab (`metadata_full` already generated; `traces/*.parquet` being extracted).

## 4. Important Files & Locations
- `benchmark/evaluation/`: `ranking_metrics.py`, `flakiness_simulator.py`
- `ml/change_risk/`: `features.py`, `pipeline.py`
- `ml/test_ranking/`: `ranker.py`
- External data dir: `%LOCALAPPDATA%\codeguard-ai\data\`

## 5. Verification & Test Results
- Full 31-test suite verified via `pytest -v` in `%LOCALAPPDATA%\codeguard-ai\venv`.

## 6. Recommended Next Action
Download the finished `traces/*.parquet` & `metadata_full/` files from Google Drive into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\` and run `EXP-R-001` (Change-Risk) and `EXP-P-001` (Real + `[SIMULATED JOINT]` Prioritisation & Ablations).
