# Project Status

- **Last Updated:** 2026-12-20
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** **M2 COMPLETED (`T-007`, `T-008`)** — Ready for Weeks 5–6 (`M3`: Core ML Refinement, Statistical Evaluation & Failure Analysis Planning).
- **Current Milestone:** **M2 COMPLETED** (`2026-12-20`); preparing kickoff for **M3 (`T-009` / `T-010`)**.
- **Overall Completion Estimate:** 2 of 7 milestones completed (`M1`, `M2`), with baseline ML prototypes (`EXP-Q-001`, `EXP-R-001`, `EXP-P-001`) already executed and `33/33` tests verified passing.

## Component Status Summary

- **Completed (`M1` & `M2`):** Foundation (`M1`), `repository_analyzer/` (`11` tests), `ml/common/` (`3` tests), `benchmark/flakeflagger/` + `ml/test_reliability/` (`EXP-Q-001`), `benchmark/defects4j/` (`854`-bug metadata + `--porcelain` SZZ + pre-fix AST candidate builder, `158` traces across 5 projects), `benchmark/evaluation/`, `ml/change_risk/` (`EXP-R-001` on `1,231` SZZ commits), `ml/test_ranking/` (`EXP-P-001` Track 3A real + Track 3B `[SIMULATED JOINT]`).
- **In Progress:** None (`T-008` completed cleanly; awaiting user direction for `M3` / `T-009`).
- **Not Started:** `ml/failure_analysis/`, `ml/explainability/`, `backend/`, `frontend/`, `github_action/`.
- **Active Blockers:** None.

See [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md), [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md), [MODULE_STATUS.md](MODULE_STATUS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
