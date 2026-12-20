# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Milestone **M2 COMPLETED (`2026-12-20`)** — Ready for Milestone **M3 (`T-009` / `T-010`)**.

## 2. Completed Work
- **M1 (`T-001`–`T-006`):** Scaffold, MIT `LICENSE`, `D-000`–`D-004`, literature/dataset/experiment docs, external `.venv`, Colab notebooks.
- **M2 (`T-007`, `T-008`):**
  - `repository_analyzer/` (`11` tests) + `ml/common/` (`3` tests) + `benchmark/flakeflagger/` & `ml/test_reliability/` (`EXP-Q-001`: `FoldMean PR-AUC=0.1430`).
  - Phase-2 Colab 5-project Defects4J trace ingestion (`158` bugs, `141` pre-existing triggers), `--porcelain` SZZ commit labeling (`1,231` commits), pre-fix AST candidate construction (`10,567` pairs), `EXP-R-001` (`HistGBDT PR=0.4720` chrono, `RF FoldPR=0.7579` cross-proj), `EXP-P-001` Track 3A (`dampened_joint R@10%=0.724`, `learned_hist_gbdt_cost_norm APFDc=0.9119`), and Track 3B `[SIMULATED JOINT]` (`WastedFlaky` cut 63%–82% vs `relevance_only`).

## 3. Current Task & Exact Status
- **Active:** None (`M2` closed and verified; awaiting user decision on `M3` kickoff scope).

## 4. Important Files & Locations
- Evaluation & Logs: `docs/EVALUATION_RESULTS.md`, `docs/EXPERIMENT_LOG.md`, `experiments/results/exp_{q,r,p}_001_results.json`
- Benchmark builders: `benchmark/defects4j/szz_and_analyzer.py`, `scripts/build_defects4j_benchmarks.py`
- ML modules: `ml/change_risk/`, `ml/test_reliability/`, `ml/test_ranking/ranker.py`
- External data dir: `%LOCALAPPDATA%\codeguard-ai\data\` (`szz_commits.parquet`, `prioritization_candidates.parquet`, FlakeFlagger CSVs)

## 5. Verification & Test Results
- Full 33-test suite verified after final edit via `pytest -v` in `%LOCALAPPDATA%\codeguard-ai\venv`: **`33 passed in 24.71s`**.

## 6. Recommended Next Action
Review M2 experimental findings with the user (`docs/EVALUATION_RESULTS.md`) and get approval for Milestone `M3` priorities: (1) full-log history + component-level `R(c)` + tuned `Q(t)` (`T-009`, `ML_METHODOLOGY.md`), and (2) statistical significance testing + cross-PR risk-budget allocation (`T-010`) before `T-011` failure analysis & explainability.
