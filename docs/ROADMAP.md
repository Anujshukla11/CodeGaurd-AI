# 12-Week Project Roadmap (Reassessed `2026-12-21`)

> **Status:** Realigned with approved Decisions `D-005`–`D-009` ([DECISION_LOG.md](DECISION_LOG.md)) after the `2026-12-21` audit. Clearly separates **Research-Critical**, **Core MVP / Product-Critical**, and **Deferred Extensions** (deferred, not removed from product vision).

## Prioritized Delivery Tiers

- **Research-Critical:** Fixes `ISS-001`–`ISS-004`, statistical rigor (Wilcoxon, CIs, effect sizes), `EXP-Q-002` + `ML_METHODOLOGY.md`, `RQ5` architecture-aware impact ablation, `ml/failure_analysis/` (`H4`), and `ml/explainability/`.
- **Core MVP / Product-Critical:** `repository_analyzer/` fixes (`ISS-005`), lean `architecture_intelligence/` (typed graph + 3 separate risks), deterministic-first `change_planner/` (incl. **`plan-vs-diff`** & optional LLM adapter interface), FastAPI + portable SQLite persistence, lean React + TypeScript UI, and GitHub Actions local/CI demo.
- **Deferred Extensions (`D-006`, Not Removed):** Real-time IDE/LSP watcher, PostgreSQL backend swap, multi-language parsing, GNNs, Docker/BugSwarm, and formal large-scale user studies.

## Phased Timeline

| Weeks | Phase | Tier Focus | Key Deliverables | Status |
|---|---|---|---|---|
| **1–2** | Research & Foundation | Foundation | Scaffold, `LICENSE`, `D-001`–`D-004`, literature review (incl. BugPrioritizeAI), 4-dataset inspection, Colab bridge | **COMPLETED** (`M1`) |
| **3–4** | Repository Analysis & Preliminary Baselines | Foundation + Baseline | `repository_analyzer/` v1, `EXP-Q-001`, 5-project Defects4J extraction, preliminary `EXP-R-001` & `EXP-P-001` (`ISS-001`–`ISS-005` identified in audit) | **COMPLETED (PRELIMINARY)** (`M2`) |
| **5–6** | Integrity Fixes & Architecture Core | **Research-Critical** + **Core Foundation** | Root `AGENTS.md`, `T-016` (`ISS-005` AST/graph fixes), `T-017` (`ISS-001`/`002` + `EXP-R-002`), `T-018` (`ISS-003`/`004` + `EXP-P-002`/`EXP-P-SIM-002` + stats), `T-020` (`architecture_intelligence/`), `T-019` (`Q(t)` + `ML_METHODOLOGY.md`) | **IN PROGRESS** (`T-016` starting) |
| **7–8** | `RQ5`, Change Planner, Failure Analysis & XAI | **Research-Critical** + **Product-Critical** | `T-021` (`RQ5` architecture ablation), `T-022` (`change_planner/` + `plan-vs-diff` + optional LLM adapter), `T-023` (`failure_analysis/` + `explainability/`) | NOT STARTED |
| **9–10** | Product MVP (API & Dashboard) | **Product-Critical** | `T-024` (FastAPI + portable SQLite persistence), `T-025` (lean React + TS dashboard covering Architecture Explorer, Change Plan, Plan-vs-Diff, Risks, Tests, Failures) | NOT STARTED |
| **11** | CI Integration & Real-Repo Demo | **Product-Critical** | `T-026` (GitHub Actions workflow, local non-PR demo on real Java repo, `REPRODUCIBILITY.md`) | NOT STARTED |
| **12** | Finalisation & Delivery | Delivery | `T-027` (final evaluation audit, research report, architecture diagram, demo video, README, release tag) | NOT STARTED |

## Exact Implementation Order (Current Phase)

1. **`T-016` (`repository_analyzer/` fixes — `ISS-005`)** *(Hard prerequisite for `T-020` and `T-018`!)*
2. **`T-017` (SZZ & verification-latency fixes — `ISS-001`, `ISS-002` + `EXP-R-002`)**
3. **`T-018` (Fair static vs coverage grid, adversarial flaky sim, Wilcoxon/CIs — `ISS-003`, `ISS-004` + `EXP-P-002`/`EXP-P-SIM-002`)**
4. **`T-020` (`architecture_intelligence/` foundation — typed layers, metrics, 3 separate risks)**
5. **`T-019` (`Q(t)` cold-start + sequential CI updater + `ML_METHODOLOGY.md`)**
6. **`T-021` (`RQ5` ablation)** → **`T-022` (`change_planner/` + `plan-vs-diff`)** → **`T-023` (`failure_analysis/` + `explainability/`)** → **`T-024`–`T-027`**.

See [TASKS.md](TASKS.md) and [MILESTONES.md](MILESTONES.md) for acceptance criteria.
