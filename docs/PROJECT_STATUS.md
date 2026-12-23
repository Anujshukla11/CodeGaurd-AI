# Project Status

- **Last Updated:** 2026-12-23 (`T-021` `EXP-P-003` & `EXP-R-003` Completed; Kept Local Pending Review)
- **Project Objective:** **CodeGuard AI** — *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (`D-005`–`D-010`).
- **Current Phase:** **Milestone M3 — `T-021` Complete (`47/47` pytest); Paused For Experimental Review Before `T-022`/`T-019`/`T-023`.**
- **Current Milestone:** **M3** (`T-016`, `T-017`, `T-018`, `T-018.1`, `T-020`, `T-021` completed).
- **Overall Completion Estimate:** 2 of 7 milestones completed (`M1`, `M2` preliminary); `M3` nearly complete (`T-019`, `T-023` remain).

## Verified State Summary (`2026-12-23`)

- **Completed & Verified (`47/47` pytest passing):**
  - `M1` Foundation (`T-001`–`T-006`), root [AGENTS.md](../AGENTS.md), approved `D-005`–`D-010`.
  - **`T-016`–`T-020` (`origin/main` @ `9eefa68`):** `repository_analyzer/` v2.1, SZZ v2 (`EXP-R-002`), fair `EXP-P-002`/`SIM-002`, `RESEARCH_REASSESSMENT.md`, and `architecture_intelligence/` v1.
  - **`T-021` (local only — NOT pushed per review policy):** `ml/test_ranking/two_stage.py`, `prioritization_candidates_v3.parquet`, `szz_v2_arch_features.parquet`, `EXP-P-003` (`exp_p_003_results.json`), and `EXP-R-003` (`exp_r_003_results.json`). Honest findings logged in [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md) & [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).
- **Preliminary Baselines Preserved (`D-008`):** `EXP-R-001`, `EXP-P-001`, `EXP-R-002`, `EXP-P-002`, `EXP-P-SIM-002` untouched.
- **Not Started:** `T-019`, `T-022` (`change_planner/` — paused pending review), `T-023` (`EXP-F-001`), `T-024`–`T-027`, optional time-boxed `T-033` (`EXP-CI-001` Colab-only).
- **Active Blockers:** None technically; **awaiting review of `T-021` evidence before pushing `T-021` or starting `T-022`.**

See [AGENTS.md](../AGENTS.md), [TASKS.md](TASKS.md), [ISSUES.md](ISSUES.md), [DECISION_LOG.md](DECISION_LOG.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
