# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective (`D-005`–`D-010` APPROVED):** *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (Java first, deterministic/validated-ML core independent of LLM APIs, optional pluggable LLM adapter).
- **Current Phase (`2026-12-23`):** **Milestone M3 IN PROGRESS** — `T-016`, `T-017`, `T-018`, `T-018.1`, and **`T-020` (`architecture_intelligence/` foundation + field-receiver mapping) COMPLETED**.

## 2. Completed Work
- **M1–M2 (`T-001`–`T-008`):** Scaffold, `LICENSE`, `D-000`–`D-004`, literature/datasets/protocol, `EXP-Q-001` (verified), preliminary `EXP-R-001` & `EXP-P-001` (preserved intact per `D-008`).
- **Governance, `T-016`, `T-017`, `T-018` (`510658c` → `c257963`):** Root `AGENTS.md`, `D-005`–`D-009`, `RQ5`, `repository_analyzer/` v2 (`ISS-005` RESOLVED), SZZ v2 & verification-latency fix (`ISS-002` RESOLVED, `ISS-001` MITIGATED), `EXP-R-002` + `exp_r_002_fold_audit.json`, `ml/common/stats.py`, `PointwiseTestRanker`, overlapping/adversarial flakiness simulator (`S0`/`S1`/`S2`), `prioritization_candidates_v2.parquet`, and `EXP-P-002` / `EXP-P-SIM-002` (`ISS-003`/`ISS-004` RESOLVED).
- **`T-018.1` (`D-010 Option 2` APPROVED WITH QUALIFICATIONS):** [RESEARCH_REASSESSMENT.md](RESEARCH_REASSESSMENT.md) forensic root-cause report; two-stage selection, configurable `max_hops` (default `2`), tiered coverage fusion, macro + `Lang`/non-`Lang` + tie-break reporting, non-punitive flaky triage, and optional time-boxed `EXP-CI-001` (`RTPTorrent`, Colab-only).
- **`T-020` (`repository_analyzer/` v2.1 + `architecture_intelligence/` v1):**
  - `repository_analyzer/{models.py,ast_parser.py,dependency_graph.py}`: `field_type_map`, `this.<field>.m()`, bare `<field>.m()`, `super.m()`, Pass-1/Pass-2 call resolution preventing duplicate-bare heuristic collisions.
  - `architecture_intelligence/{__init__.py,graph_builder.py,graph_metrics.py,impact_and_risk.py,tests/test_architecture_intelligence.py}`: separated layers (`class_graph`, overload-safe `method_call_graph`, `package_graph`, `test_to_prod_edges`, `< cutoff_ts` `co_change_graph`), prod-only `Ca`/`Ce`/Instability/`PageRank`/`Betweenness` + `call_cohesion_proxy`, configurable `max_hops` (default `2`, tested `1..4`), and 3 strictly distinct risk dataclasses (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`).
  - `pyproject.toml`: added `architecture_intelligence/tests` to `testpaths`.

## 3. Current Task & Exact Status
- **Status:** **`T-021` (`EXP-P-003` & `EXP-R-003`) COMPLETED locally (NOT pushed)** — paused for evidence review before pushing `T-021` or starting `T-019`, `T-022`, `T-023`, or optional `T-033`.
- **Git Remote:** `T-020` pushed cleanly (`origin/main` @ `9eefa68`); `T-021` commit stays local pending review.

## 4. Remaining Open Audit Issues (`docs/ISSUES.md`)
- `ISS-001` (MITIGATED — residual `19.2x` churn confound documented), `ISS-006` (tight `C:` disk; leftover `%TEMP%\cg_bare_*` cleaned; **never download `RTPTorrent`'s `~5.0 GB` zip locally**; EOL-only diffs). `ISS-002`, `ISS-003`, `ISS-004`, `ISS-005` are **RESOLVED**.

## 5. Verification & Test Results
- Full test suite verified after `T-021`: **`47 passed in 12.63s`** (`0` failures, `0` skipped across all 5 test packages).

## 6. Approved Architecture & Guardrails (Do Not Change Without Approval)
- `D-005`–`D-010`: Deterministic core (`no LLM`), portable SQLite→PostgreSQL DAO, `plan-vs-diff` core, preserve preliminary runs, `RQ5` secondary, never force significance, two-stage + non-punitive flaky triage direction, configurable `max_hops` (default `2`), 3 strictly distinct risk scores, separate `co_change_graph`.

## 7. Recommended Next Action
Review `T-021` empirical findings (notably `syntax_h2` noise reduction `55.2%→23.4%`, `Cli` fan-in at `dist=1`, `diverse_pool` vs `diverse_tier`, `tiered_cov` fix over `max`-fusion, and `A4-F2` inconclusive CIs). Then proceed to **`T-019` (`EXP-Q-002` + `ML_METHODOLOGY.md`)** and **`T-023` (`EXP-F-001` non-punitive flaky triage)**, optionally piloting **`T-033` (`EXP-CI-001` `RTPTorrent` Colab feasibility)** before finalizing `T-022` (`change_planner/`).
