# Project Status

- **Last Updated:** 2026-12-20
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 3–4 — Repository Analysis & Baselines (Milestone **M2 IN PROGRESS**).
- **Current Milestone:** **M2** (`T-007` completed; `T-008a` local FlakeFlagger baseline `EXP-Q-001` completed; awaiting user's Colab Defects4J pilot exports for `T-008b`).
- **Overall Completion Estimate:** 1 of 7 milestones completed (`M1`), `M2` substantial progress (`repository_analyzer/` + FlakeFlagger `EXP-Q-001` done).

## Component Status Summary

- **Completed:** Foundation (`M1`), `repository_analyzer/` (`T-007`), `ml/common/`, `benchmark/flakeflagger/`, and `ml/test_reliability/` baseline `EXP-Q-001` (`T-008a`, `21/21` tests passing).
- **Waiting on User / Colab (`T-008b`):** User running fixed [defects4j_pilot_colab.ipynb](../benchmark/colab/defects4j_pilot_colab.ipynb) on Google Colab and downloading `metadata/` + `pilot_summary.parquet` into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
- **Not Started:** `ml/change_risk/`, `ml/test_ranking/`, `ml/failure_analysis/`, `ml/explainability/`, `backend/`, `frontend/`, `github_action/`.
- **Active Blockers:** None.

See [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md), [MODULE_STATUS.md](MODULE_STATUS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
