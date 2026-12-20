# Project Status

- **Last Updated:** 2026-12-21 (`D-005`–`D-009` Approved; `AGENTS.md` Created; `T-016` Completed)
- **Project Objective:** **CodeGuard AI** — *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (`D-005`–`D-009`).
- **Current Phase:** **Milestone M3 IN PROGRESS** (Research Integrity Fixes & Architecture Foundation).
- **Current Milestone:** **M3** (`T-016` completed & verified; next: `T-017` SZZ/verification-latency fixes & `EXP-R-002`, then `T-018` fair `EXP-P-002` / `EXP-P-SIM-002`, then `T-020` `architecture_intelligence/`).
- **Overall Completion Estimate:** 2 of 7 milestones completed (`M1`, `M2` preliminary baselines); `M3` started (`1/5` tasks done: `T-016`).

## Verified State Summary (`2026-12-21`)

- **Completed & Verified (`35/35` pytest passing):**
  - `M1` Foundation (`T-001`–`T-006`) + root [AGENTS.md](../AGENTS.md) + approved `D-005`–`D-009`.
  - **`T-016` (`ISS-005` RESOLVED):** `repository_analyzer/` v2 (`13/13` tests): field/param/return/`throws` extraction, `@Override`, overload `signature_key`, edge provenance (`syntax_direct` / `inferred_heuristic` / `package_wildcard`), wildcard cliques excluded by default, self-call false-positive guard.
  - `EXP-Q-001` verified directly from JSON (`FoldMean PR-AUC=0.1430` best).
- **Preliminary Baselines Preserved (`D-008`):** `EXP-R-001` & `EXP-P-001` kept intact pending `ISS-001`–`ISS-004` remediation (`T-017`, `T-018`).
- **Not Started:** `architecture_intelligence/` (`T-020` — unblocked now by `T-016`!), `change_planner/` (`T-022`), `ml/failure_analysis/` & `ml/explainability/` (`T-023`), `backend/` (`T-024`, SQLite-first portable DAO), `frontend/` (`T-025`), `github_action/` (`T-026`).
- **Active Blockers:** None. (`C:` free space monitored at `4.57 GB`.)

See [AGENTS.md](../AGENTS.md), [TASKS.md](TASKS.md), [ISSUES.md](ISSUES.md), [DECISION_LOG.md](DECISION_LOG.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
