# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective (`D-005`–`D-009` APPROVED):** *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (Java first, deterministic/validated-ML core independent of LLM APIs, optional pluggable LLM adapter).
- **Current Phase (`2026-12-21`):** **Milestone M3 IN PROGRESS** — `AGENTS.md` created, planning docs reconciled, and **`T-016` (`ISS-005` `repository_analyzer/` AST/graph foundation) COMPLETED**.

## 2. Completed Work
- **M1–M2 (`T-001`–`T-008`):** Scaffold, `LICENSE`, `D-000`–`D-004`, literature/datasets/protocol, `EXP-Q-001` (verified), preliminary `EXP-R-001` & `EXP-P-001` (preserved intact per `D-008`).
- **Governance & `T-016` (`510658c`, `55c8abd`):** Root `AGENTS.md`, `D-005`–`D-009`, `RQ5`, `T-016`–`T-032`, `repository_analyzer/` v2 (`ISS-005` RESOLVED).
- **`T-017` (`ISS-002` RESOLVED; `ISS-001` MITIGATED & AUDITED):**
  - `benchmark/defects4j/szz_and_analyzer.py`: Added `is_meaningful_code_line`, `parse_numstat_output`, `-w -M -C`, pure-insertion skipping, and `committer-time < fixed_ts` guard.
  - `ml/change_risk/{features.py, pipeline.py}`: Mandatory `label_available_ts_col` verification-latency guard (`earliest_fixed_ts < current_ts`), `evaluate_per_project_chronological`, and `bootstrap_pr_auc_delta_ci`.
  - `scripts/build_szz_v2_and_audit.py` & `scripts/run_exp_r_002.py` -> `szz_commits_v2.parquet` (`1,132` non-empty rows, `199` buggy), `szz_v1_vs_v2_audit.json` (`45` dropped, `23` added, `176` kept; `37` empty clean dropped; `19.2x` median churn confound persists), and `exp_r_002_results.json` (`RF balanced+sigmoid` CP-FoldPR `0.7267` all / `0.6670` `no_bulk`; `4/5` per-project splits low power with `1–3` test positives).

## 3. Current Task & Exact Status
- **Status:** **`T-017` COMPLETED — Paused for Project Owner review** before starting `T-018` (`EXP-P-002`/`EXP-P-SIM-002`) or `T-020` (`architecture_intelligence/`).

## 4. Remaining Open Audit Issues (`docs/ISSUES.md`)
- `ISS-001` (MITIGATED — residual `19.2x` size confound & false-negative trade-off documented), `ISS-003` (`T-018`), `ISS-004` (`T-018`), `ISS-006` (`4.57 GB` free disk, `36` EOL-only diffs).

## 5. Verification & Test Results
- Full test suite verified after `T-017`: **`37 passed in 26.41s`** (`0` failures, `0` skipped).
- `exp_r_001_results.json` and `szz_commits.parquet` verified untouched.

## 6. Approved Architecture & Guardrails (Do Not Change Without Approval)
- `D-005`: Extend `repository_analyzer/` + lean `architecture_intelligence/` & `change_planner/` sharing canonical entities.
- `D-006`: SQLite MVP behind portable DAO/repository interface (PostgreSQL-ready later); `plan-vs-diff` stays core; deferred items preserved in `TASKS.md` (`T-028`–`T-032`).
- `D-007`: Zero LLM dependency in engineering intelligence layer.
- `D-008`: Preserve preliminary experiments; add `RQ5`; never force statistical significance.

## 7. Recommended Next Action
Review `T-017` SZZ v1-vs-v2 audit, protocol trade-offs (`per-project` low power vs `pooled` vs `cross-project`), and `EXP-R-002` results with the user, confirm final `R(c)` evaluation protocol preference, and request approval to begin **`T-018`** (`EXP-P-002` & `EXP-P-SIM-002`).
