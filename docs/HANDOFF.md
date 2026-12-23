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
- **Status:** **`T-023` perf + restart-safety patch verified locally (`62/62` pytest; `~1.25 hr` est.); full `EXP-F-001` NOT launched.** Revised `REPOSITORY_DATA_ENGINE_PROPOSAL.md` ready for review. `T-022`, `T-033`, UI/backend, and Data Engine implementation remain on hold.
- **Git Remote:** `origin/main` @ `0e8ee3b` (pushed cleanly); perf/checkpoint patch stays local pending review.

## 4. Remaining Open Audit Issues (`docs/ISSUES.md`)
- `ISS-001` (MITIGATED — residual `19.2x` churn confound; `17.58%` sampled prev), `ISS-006` (`3.14 GB` free `C:` disk; no bulk downloads; EOL-only diffs). `ISS-002`–`ISS-005` **RESOLVED**.

## 5. Verification & Test Results
- Full test suite verified: **`62 passed in 18.47s`** (`0` failures, `0` skipped); exact JSON equivalence vs `0e8ee3b` (`0` numeric/structural diffs); `10`-bug `S2` profile **`174.96s → 2.16s`**.

## 6. Approved Architecture & Guardrails (Do Not Change Without Approval)
- `D-005`–`D-012`: Deterministic core (`no LLM`), portable SQLite→PostgreSQL DAO, preserve prior runs, `T-019` closed, `SequentialReliabilityEstimator` unchanged, `Fail→Fail` invariant, strict LOPO tuning, fair total+rerun budgets, honest 4-repo Data Engine cohort (`commons-lang` never in `test_unseen`).

## 7. Recommended Next Action
Review the local `T-023` performance & checkpoint/resume commit (`62/62`, `~1.25 hr` est.) and decide whether to push and authorize launching `scripts/run_exp_f_001.py --approved-full-run` (with automatic per-scenario checkpoints).
