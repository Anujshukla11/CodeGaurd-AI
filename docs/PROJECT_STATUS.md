# Project Status

- **Last Updated:** 2026-12-23 (`D-010 Option 2` Approved; `T-020` `architecture_intelligence/` Completed)
- **Project Objective:** **CodeGuard AI** — *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (`D-005`–`D-010`).
- **Current Phase:** **Milestone M3 — Architecture Intelligence Foundation Done (`T-020`); Ready for `T-021` (`EXP-P-003`/`EXP-R-003`).**
- **Current Milestone:** **M3** (`T-016`, `T-017`, `T-018`, `T-018.1`, `T-020` completed).
- **Overall Completion Estimate:** 2 of 7 milestones completed (`M1`, `M2` preliminary); `M3` substantially complete (`T-016`–`T-018.1`, `T-020` done; `T-019`, `T-021`, `T-023` remain).

## Verified State Summary (`2026-12-23`)

- **Completed & Verified (`45/45` pytest passing):**
  - `M1` Foundation (`T-001`–`T-006`), root [AGENTS.md](../AGENTS.md), approved `D-005`–`D-010`.
  - **`T-016` (`ISS-005` RESOLVED):** `repository_analyzer/` v2 (`13/13` tests).
  - **`T-017` (`ISS-002` RESOLVED; `ISS-001` MITIGATED & AUDITED):** SZZ v2 (`EXP-R-002`) + confirmed 4-tier protocol + held-out per-project fold audit (`exp_r_002_fold_audit.json`).
  - **`T-018` (`ISS-003` & `ISS-004` RESOLVED):** `ml/common/stats.py`, `prioritization_candidates_v2.parquet`, `PointwiseTestRanker`, overlapping/adversarial flakiness simulator (`S0`/`S1`/`S2`), and verified `EXP-P-002` & `EXP-P-SIM-002`.
  - **`T-018.1` (`D-010 Option 2` APPROVED):** Forensic root-cause reassessment ([RESEARCH_REASSESSMENT.md](RESEARCH_REASSESSMENT.md)) and approved two-stage selection + non-punitive flaky triage direction.
  - **`T-020` (`architecture_intelligence/` v1 + `repository_analyzer/` v2.1):** Field-variable→type receiver mapping (`this.authService.verify()`, `super.m()`, bare field receivers, zero false collision), separated `class_graph` / `method_call_graph` / `package_graph` / `test_to_prod_edges` / temporal-cutoff `co_change_graph`, prod-only coupling & `call_cohesion_proxy`, configurable `max_hops` (default `2`, tested `1..4`), and 3 strictly distinct risk dataclasses (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`).
  - `EXP-Q-001` verified directly from JSON.
- **Preliminary Baselines Preserved (`D-008`):** `EXP-R-001` & `EXP-P-001` kept untouched.
- **Not Started:** `T-021` (`EXP-P-003` & `EXP-R-003`), `T-019` (`Q(t)` + `ML_METHODOLOGY.md`), `T-022` (`change_planner/` — not authorised yet), `T-023` (`EXP-F-001`), `T-024`–`T-027`, optional time-boxed `T-033` (`EXP-CI-001` `RTPTorrent`, Colab-only).
- **Active Blockers:** None technically; **paused after `T-020` for review before `T-021` / `T-019` / `T-023` (or optional Colab `EXP-CI-001`).**

See [AGENTS.md](../AGENTS.md), [TASKS.md](TASKS.md), [ISSUES.md](ISSUES.md), [DECISION_LOG.md](DECISION_LOG.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
