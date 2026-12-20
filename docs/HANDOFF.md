# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective (`D-005`–`D-009` APPROVED):** *An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform* (Java first, deterministic/validated-ML core independent of LLM APIs, optional pluggable LLM adapter).
- **Current Phase (`2026-12-21`):** **Milestone M3 IN PROGRESS** — `AGENTS.md` created, planning docs reconciled, and **`T-016` (`ISS-005` `repository_analyzer/` AST/graph foundation) COMPLETED**.

## 2. Completed Work
- **M1–M2 (`T-001`–`T-008`):** Scaffold, `LICENSE`, `D-000`–`D-004`, literature/datasets/protocol, `EXP-Q-001` (verified), preliminary `EXP-R-001` & `EXP-P-001` (preserved intact per `D-008`).
- **Governance & Planning (`D-005`–`D-009`):** Root `AGENTS.md`, `DECISION_LOG.md`, `RESEARCH_QUESTIONS.md` (`RQ5`), `SYSTEM_ARCHITECTURE.md`, `ROADMAP.md`, `MILESTONES.md`, `TASKS.md` (`T-016`–`T-032`), preliminary banners on `EVALUATION_RESULTS.md` & `EXPERIMENT_LOG.md`.
- **`T-016` (`ISS-005` RESOLVED):** Upgraded `repository_analyzer/{models.py,ast_parser.py,dependency_graph.py}` + 2 new tests (`field_type`, `param_type`, `return_type`, `throws_type`, `@Override`, overload `signature_key`, edge provenance, wildcard cliques excluded by default, self-method call guard).

## 3. Current Task & Exact Status
- **Next:** **`T-017`** (`RESEARCH-CRITICAL`, P0) — Fix `ISS-001` (SZZ `-w -M -C`, comment/blank filtering, `--numstat` without `50k` truncation, drop empty diffs) & `ISS-002` (verification-latency leakage in `prior_buggy_file_commits`), rebuild SZZ v2, run `EXP-R-002` (preserving `EXP-R-001`).

## 4. Remaining Open Audit Issues (`docs/ISSUES.md`)
- `ISS-001` (`T-017`), `ISS-002` (`T-017`), `ISS-003` (`T-018`), `ISS-004` (`T-018`), `ISS-006` (partially resolved; `4.57 GB` free disk monitored, `36` EOL-only diffs untouched).

## 5. Verification & Test Results
- Full test suite verified after `T-016`: **`35 passed in 25.56s`** (`0` failures, `0` skipped) via `%LOCALAPPDATA%\codeguard-ai\venv\Scripts\python.exe -m pytest -v`.

## 6. Approved Architecture & Guardrails (Do Not Change Without Approval)
- `D-005`: Extend `repository_analyzer/` + lean `architecture_intelligence/` & `change_planner/` sharing canonical entities.
- `D-006`: SQLite MVP behind portable DAO/repository interface (PostgreSQL-ready later); `plan-vs-diff` stays core; deferred items preserved in `TASKS.md` (`T-028`–`T-032`).
- `D-007`: Zero LLM dependency in engineering intelligence layer.
- `D-008`: Preserve preliminary experiments; add `RQ5`; never force statistical significance.

## 7. Recommended Next Action
Execute **`T-017`** (fix `ISS-001` & `ISS-002` + run `EXP-R-002`), then **`T-018`** (`EXP-P-002` & `EXP-P-SIM-002` w/ Wilcoxon & bootstrap CIs), then **`T-020`** (`architecture_intelligence/` — now unblocked by `T-016`!).
