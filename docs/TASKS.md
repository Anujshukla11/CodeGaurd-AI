# Project Task Board

Allowed statuses: `NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `IN REVIEW`, `COMPLETED`, `DEFERRED`.

| Task ID | Description | Priority | Status | Dependencies | Owner | Acceptance Criteria |
|---|---|---|---|---|---|---|
| **T-001** | Inspect environment, initialize `codeguard-ai` repo, Git, and documentation memory scaffold | P0 | **COMPLETED** | None | Orchestrator | Clean repo on `main`, `.gitignore` verified, zero secrets, initial commit (`8d914ec`) |
| **T-002** | Discuss and approve Decisions `D-001`–`D-004` | P0 | **COMPLETED** | T-001 | User + Orchestrator | Decisions logged as APPROVED in `DECISION_LOG.md`; `LICENSE` added; `BLK-001` resolved |
| **T-003** | Conduct literature & prior-art review (incl. BugPrioritizeAI) and author `docs/RESEARCH_BACKGROUND.md` | P0 | **COMPLETED** | T-001 | Orchestrator | Primary citations verified; BugPrioritizeAI & prior-art gap matrix documented |
| **T-004** | Inspect Defects4J, FlakeFlagger, IDoFT, BugSwarm and author `docs/DATASETS.md` | P0 | **COMPLETED** | T-002 (D-001) | Orchestrator | Verified inspection report for all 4 datasets; BugSwarm Docker/API constraints documented |
| **T-005** | Define leak-free temporal & cross-project validation protocol, baseline specs, and author `docs/EXPERIMENTS.md` | P0 | **COMPLETED** | T-002–T-004 | Orchestrator | Split rules, leakage guards, baselines, metrics, and budget thresholds locked |
| **T-006** | Configure external Python venv (outside OneDrive), pin M1–M2 deps, verify `pytest`, and add Colab pilot extractor | P0 | **COMPLETED** | T-002 (D-001, D-002) | Orchestrator | External `.venv` running `pytest` cleanly (`2 passed`); Colab notebook validated |
| **T-007** | Implement `repository_analyzer/` (Git diff, `tree-sitter-java` AST, NetworkX dependency graph, test/JaCoCo mapper) + unit tests | P1 | **COMPLETED** | T-006 | Orchestrator | Verified diff-to-method + test mapping on temp Java Git repo; 11/11 module tests pass |
| **T-008** | Ingest FlakeFlagger (`EXP-Q-001`) + Colab Defects4J 5-project traces (`EXP-R-001`, `EXP-P-001`) & initial prioritisation baselines | P1 | **COMPLETED** | T-004, T-005, T-006 | ML Engineer + User | Verified `EXP-Q-001`, `EXP-R-001`, and `EXP-P-001` logged in `EXPERIMENT_LOG.md` & `EVALUATION_RESULTS.md`; `33/33` tests pass |
| **T-009** | Refine Change-Risk (`R(c)`, full git-log history + file/component risk) & Test-Reliability (`Q(t)`, LightGBM/calibration) models + author `docs/ML_METHODOLOGY.md` | P1 | NOT STARTED | T-005, T-008 | ML Engineer | Per-project temporal & `GroupKFold` calibration improvements verified; `ML_METHODOLOGY.md` authored |
| **T-010** | Run statistical significance tests (Wilcoxon / bootstrap CIs), expanded prioritization ablations (`10%/25%/50%`), & cross-PR risk-budget allocation | P1 | NOT STARTED | T-009 | ML Engineer | Verified significance analysis & final prioritisation comparison in `EVALUATION_RESULTS.md` |
| **T-011** | Implement failure analysis classifier & explainability module (feature attributions, SHAP, evidence summaries) | P1 | NOT STARTED | T-009, T-010 | ML Engineer | Verified outputs with calibrated confidence and selective rerun recommendations |
| **T-012** | Build FastAPI backend, schemas, persistence layer, and API/DB tests | P1 | NOT STARTED | T-007, T-010, T-011 | Backend Engineer | Documented endpoints in `API_DOCUMENTATION.md`; tests pass |
| **T-013** | Build React + TypeScript interactive dashboard (`frontend/`) and UI verification | P1 | NOT STARTED | T-012 | Frontend Engineer | Interactive views for risk, prioritised tests, reliability, failure analysis, evidence |
| **T-014** | Build GitHub Actions workflow (`github_action/`), local non-PR demo, and real-repository validation | P1 | NOT STARTED | T-012, T-013 | Backend + QA | Local demo & CI action run verified end-to-end |
| **T-015** | Final evaluation audit, documentation sync, architecture diagram, demo, and final code review | P1 | NOT STARTED | T-010–T-014 | Orchestrator + QA | All docs reconciled with code/tests; reproducible final release |
