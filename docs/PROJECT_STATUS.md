# Project Status

- **Last Updated:** 2026-12-20
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 3–4 — Repository Analysis & Baselines (Milestone **M2 IN PROGRESS**).
- **Current Milestone:** **M2** (`T-007` completed; `T-008a` FlakeFlagger baseline `EXP-Q-001` completed; `T-008b` Defects4J 17-project metadata (`854` bugs) unpacked & `benchmark/defects4j/` implemented — Phase-2 Colab trace/duration extraction next).
- **Overall Completion Estimate:** 1 of 7 milestones completed (`M1`), `M2` progressing (`repository_analyzer/`, FlakeFlagger `EXP-Q-001`, and Defects4J metadata loader done).

## Component Status Summary

- **Completed:** Foundation (`M1`), `repository_analyzer/` (`T-007`), `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/` (`EXP-Q-001`), `benchmark/defects4j/` metadata loader (`854` bugs), `benchmark/evaluation/`, `ml/change_risk/`, and `ml/test_ranking/` engines + unit tests.
- **In Progress (`T-008b`):** User running Cell 4 of self-contained [defects4j_trace_extractor.ipynb](../benchmark/colab/defects4j_trace_extractor.ipynb) in Colab (`traces/*.parquet` for `Csv`, `Codec`, `Time`, `Cli`, `Lang`).
- **Not Started:** `ml/failure_analysis/`, `ml/explainability/`, `backend/`, `frontend/`, `github_action/`.
- **Active Blockers:** None.

See [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md), [MODULE_STATUS.md](MODULE_STATUS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
