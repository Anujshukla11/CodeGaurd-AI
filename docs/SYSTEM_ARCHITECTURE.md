# System Architecture

> **Status:** High-level logical architecture only. Specific parser libraries, storage engines, and compute/benchmark environments are **PENDING** user decisions (`D-001` through `D-003` in [DECISION_LOG.md](DECISION_LOG.md)).

## Architectural Principles

1. **Separation of Concerns:** Keep offline benchmarking/training (`benchmark/`, `experiments/`) cleanly separated from production inference (`repository_analyzer/`, `ml/`, `backend/`).
2. **Evidence & Calibration First:** Models output calibrated probabilities and structured evidence rather than opaque binary labels.
3. **Single-Language Initial Scope:** Target **Java** (Maven/JUnit/JaCoCo ecosystem) first for coherent tooling and benchmark alignment.
4. **Simplicity Before Complexity:** Start with interpretable tabular/graph features and calibrated linear/tree baselines before considering heavier architectures (e.g., GNNs or PyTorch).

## Logical Data Flow

```text
Git Diff / PR + Execution History (+ Optional JaCoCo Coverage)
        │
        ▼
[1. Repository Analyzer] (`repository_analyzer/`)
  ├── Git diff extraction (changed files, hunks)
  ├── Java AST & method-level change extraction (Parser: PENDING D-002)
  ├── Dependency graph construction (NetworkX)
  └── Test-to-code mapping
        │
        ▼
[2. ML Scoring & Analysis Engines] (`ml/`)
  ├── Change-Risk Predictor: R(c) / method-level risk + calibration
  ├── Test-Reliability Predictor: Q(t) + calibration (distinct from relevance)
  ├── Relevance & Cost-Sensitive Prioritiser: P(t, c) under CI budget
  ├── Failure Analyser: Regression-associated / Flaky candidate / Env / Inconclusive
  └── Explainability Engine: Feature attributions, evidence trails, rerun rationale
        │
        ▼
[3. Backend Service & Persistence] (`backend/`)
  ├── FastAPI REST endpoints & schema validation (Pydantic)
  └── Persistent relational storage (SQLite local / PostgreSQL optional)
        │
        ├─────────────────────────────────┐
        ▼                                 ▼
[4. Web Dashboard] (`frontend/`)   [5. CI Integration] (`github_action/`)
  └── React + TypeScript UI          └── GitHub Actions + local CLI demo
```

## Planned Component Modules

| Component | Path | Status | Key Dependency / Open Decision |
|---|---|---|---|
| Repository Analyser | `repository_analyzer/` | NOT STARTED | Parser choice (`D-002`: Tree-sitter vs. JavaParser) |
| Change-Risk Engine | `ml/` (`change_risk/`) | NOT STARTED | Dataset split & leakage rules (`D-003`) |
| Test-Reliability Engine | `ml/` (`test_reliability/`) | NOT STARTED | FlakeFlagger / IDoFT schema inspection |
| Test-Ranking Engine | `ml/` (`test_ranking/`) | NOT STARTED | Heuristic vs. learned ranker comparison |
| Failure Analysis | `ml/` (`failure_analysis/`) | NOT STARTED | Selective rerun & calibration rules |
| Explainability | `ml/` (`explainability/`) | NOT STARTED | Model choice & evidence schema |
| Benchmark Suite | `benchmark/` | NOT STARTED | Compute & Java environment (`D-001`) |
| Backend API | `backend/` | NOT STARTED | Core ML contracts |
| Frontend UI | `frontend/` | NOT STARTED | Backend API contracts |
| GitHub Action | `github_action/` | NOT STARTED | Backend / CLI pipeline |

## Related Documents

- [MODULE_STATUS.md](MODULE_STATUS.md)
- [DECISION_LOG.md](DECISION_LOG.md)
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)
