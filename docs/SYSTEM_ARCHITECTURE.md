# System Architecture

> **Status:** Updated `2026-12-21` following approved Decisions `D-005`–`D-009` ([DECISION_LOG.md](DECISION_LOG.md)). Engineering Intelligence layer is **100% independent** of any external LLM API (`D-007`).

## Architectural Principles

1. **Two-Layer Separation (`D-007`):** Deterministic / validated-ML engineering intelligence is the **sole source of truth**. Any LLM is an optional, pluggable adapter consuming structured JSON to translate natural-language queries and explain verified findings.
2. **Canonical Shared Entities (`D-005`):** `repository_analyzer/`, `architecture_intelligence/`, `change_planner/`, and `ml/` share typed contracts (`ChangedFile`, `JavaFileInfo`, `JavaMethod`, `TestCaseRecord`, graph & evidence schemas) without duplicating parsing or graph logic.
3. **Separated Relationship Types & Provenance:** Structural dependencies (`syntax_direct`), heuristic call matches (`inferred_heuristic`), wildcard imports (`package_wildcard`), and Git `co_change` edges remain explicitly typed and never conflated.
4. **Three Distinct Risk Concepts:** **Component Risk**, **Change Risk**, and **Propagation Risk** are computed and reported separately—never merged into one opaque score.
5. **Portable Persistence (`D-006`):** Local MVP uses **SQLite** behind a modular repository/DAO interface so **PostgreSQL** can be substituted later without rewriting domain logic.
6. **Single-Language Core:** **Java** first (Maven/JUnit/JaCoCo + `tree-sitter-java`); multi-language support is deferred.

## Logical Architecture & Data Flow

```text
Git Repository (Diffs, Source, History) + Optional Surefire / JaCoCo XML
        │
        ▼
┌──────────────────────────────────────────────────────────────────────┐
│ ENGINEERING INTELLIGENCE LAYER (Source of Truth — No LLM Required)   │
│                                                                      │
│ [1. repository_analyzer/]  ── Canonical AST, Diff & XML Extraction   │
│   • Git diff & strict past-only commit history                       │
│   • tree-sitter-java AST (fields, params, returns, throws, overloads)│
│   • Class/method dependency extraction + Surefire/JaCoCo XML parsers │
│                                                                      │
│ [2. architecture_intelligence/]  ── Typed Graph, Metrics & 3 Risks   │
│   • Separated structural, contract/override, test & co-change layers │
│   • Coupling (Ca, Ce, Instability), centrality, cohesion (justified) │
│   • Typed impact propagation paths                                   │
│   • Distinct Component Risk, Change Risk, and Propagation Risk       │
│                                                                      │
│        ┌─────────────────────────────────┴──────────────────┐        │
│        ▼                                                    ▼        │
│ [3. change_planner/] (Before & During)       [4. ml/] (After Coding) │
│   • AST / BM25 seed retrieval                  • change_risk/ R(c)   │
│   • 5-category file recommender                • test_reliability/   │
│   • Prerequisite task DAG + topo sort            Q(t) prior + CI upd │
│   • Plan-vs-diff drift checker (Stage B)       • test_ranking/       │
│   • Human approve / edit state                 • failure_analysis/   │
│                                                • explainability/     │
└────────────────────────────────────┬─────────────────────────────────┘
                                     ▼ (Structured, Traceable JSON)
┌──────────────────────────────────────────────────────────────────────┐
│ [5. Optional LLM Assistance Layer] (Pluggable — Disabled By Default) │
│   • NL request → structured query hints; grounded prose explanations │
│   • Never invents files, methods, edges, tests, or risk metrics      │
└────────────────────────────────────┬─────────────────────────────────┘
                                     ▼
[6. backend/] (FastAPI + Portable Persistence Port: SQLite MVP → PG-ready)
        │
        ├────────────────────────────────────┐
        ▼                                    ▼
[7. frontend/] (React + TypeScript)   [8. github_action/]
  • Architecture Explorer               • PR / commit workflow + local demo
  • Change Planning & Plan-vs-Diff
  • Impact & 3-Risk Analysis
  • Prioritised Tests, Reliability & Failure Analysis
```

## Module Status Overview

See [MODULE_STATUS.md](MODULE_STATUS.md) for verified implementation and test status of every module.

## Related Documents

- [AGENTS.md](../AGENTS.md)
- [DECISION_LOG.md](DECISION_LOG.md)
- [TASKS.md](TASKS.md)
- [MODULE_STATUS.md](MODULE_STATUS.md)
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
