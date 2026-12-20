# Project Status

- **Last Updated:** 2026-12-20
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 3–4 — Repository Analysis & Baselines (Milestone **M2 IN PROGRESS**).
- **Current Milestone:** **M2** (`T-007` completed; `T-008a` FlakeFlagger baseline `EXP-Q-001` completed; `T-008b` Defects4J 17-project metadata (`854` bugs) unpacked & `benchmark/defects4j/` implemented — Phase-2 Colab trace/duration extraction next).
- **Overall Completion Estimate:** 1 of 7 milestones completed (`M1`), `M2` progressing (`repository_analyzer/`, FlakeFlagger `EXP-Q-001`, and Defects4J metadata loader done).

## Component Status Summary

- **Completed:** Foundation (`M1`), `repository_analyzer/` (`T-007`), `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/` (`EXP-Q-001`), and `benchmark/defects4j/` metadata loader (`854` bugs across `17` projects).
- **In Progress (`T-008b`):** Phase-2 Colab trace/diff/duration extraction (`benchmark/colab/defects4j_trace_extractor.ipynb`) for Change-Risk `R(c)` and Prioritisation `P(t, c)`.
- **Not Started:** `ml/change_risk/`, `ml/test_ranking/`, `ml/failure_analysis/`, `ml/explainability/`, `backend/`, `frontend/`, `github_action/`.
- **Active Blockers:** None.

See [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md), [MODULE_STATUS.md](MODULE_STATUS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
