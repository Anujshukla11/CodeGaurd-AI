# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective (`D-005`–`D-009` APPROVED):** *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (Java first, deterministic/validated-ML core independent of LLM APIs, optional pluggable LLM adapter).
- **Current Phase (`2026-12-21`):** **Milestone M3 IN PROGRESS** — `AGENTS.md` created, planning docs reconciled, and **`T-016` (`ISS-005` `repository_analyzer/` AST/graph foundation) COMPLETED**.

## 2. Completed Work
- **M1–M2 (`T-001`–`T-008`):** Scaffold, `LICENSE`, `D-000`–`D-004`, literature/datasets/protocol, `EXP-Q-001` (verified), preliminary `EXP-R-001` & `EXP-P-001` (preserved intact per `D-008`).
- **Governance, `T-016` & `T-017` (`510658c`, `55c8abd`, `28cbf26`, `ca14a64`):** Root `AGENTS.md`, `D-005`–`D-009`, `RQ5`, `repository_analyzer/` v2 (`ISS-005` RESOLVED), SZZ v2 & verification-latency fix (`ISS-002` RESOLVED, `ISS-001` MITIGATED), `EXP-R-002` + `exp_r_002_fold_audit.json` (`RF bal+sig` beats churn on 5/5 held-out projects: `Cli 0.8156`, `Codec 0.8335`, `Csv 0.5968`, `Lang 0.6862`, `Time 0.7013`).
- **`T-018` (`ISS-003` & `ISS-004` RESOLVED):**
  - `ml/common/stats.py` (Wilcoxon signed-rank, rank-biserial `r`, paired bootstrap 95% CI, Holm-Bonferroni).
  - `ml/test_ranking/ranker.py` (`PointwiseTestRanker` accurately documented as pointwise classifier, NOT LambdaMART; `feature_columns` restriction; `cost_mode` `none`/`raw`/`dampened`; `hybrid_static_cov*`).
  - `benchmark/evaluation/flakiness_simulator.py` (`allow_flaky_fault_tests=True` default; `S0` clean ref, `S1` uniform overlap, `S2` adversarial `25%` fault-flaky).
  - `scripts/{build_candidates_v2.py, run_exp_p_002.py}` → `prioritization_candidates_v2.parquet` & `exp_p_002_results.json` (`EXP-P-001` preserved intact).

## 3. Current Task & Exact Status
- **Status:** **`T-018` COMPLETED — Paused for Project Owner review** before starting **`T-020`** (`architecture_intelligence/`).

## 4. Remaining Open Audit Issues (`docs/ISSUES.md`)
- `ISS-001` (MITIGATED — residual `19.2x` churn confound documented), `ISS-006` (`4.57 GB` free disk, `36` EOL-only diffs). `ISS-002`, `ISS-003`, `ISS-004`, `ISS-005` are **RESOLVED**.

## 5. Verification & Test Results
- Full test suite verified after `T-018`: **`40 passed in 19.71s`** (`0` failures, `0` skipped).
- All prior JSONs (`exp_q_001`, `exp_r_001`, `exp_r_002`, `exp_p_001`) preserved untouched.

## 6. Approved Architecture & Guardrails (Do Not Change Without Approval)
- `D-005`–`D-009`: Deterministic core (`no LLM`), portable SQLite→PostgreSQL DAO, `plan-vs-diff` core, preserve preliminary runs, `RQ5` secondary, never force significance.

## 7. Recommended Next Action
Review `T-018` findings (especially `dampened_joint` beating `pointwise_hist_gbdt` in fair `static_only` runs, non-significance vs `relevance_only`, and `S2` shrinking `WastedFlaky` cut from `-72%` to `-43%` with real flaky-fault trade-offs) and approve starting **`T-020` (`architecture_intelligence/`)**.
