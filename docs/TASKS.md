# Project Task Board

Allowed statuses: `NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `IN REVIEW`, `COMPLETED`, `DEFERRED`.

| Task ID | Description | Priority | Status | Dependencies | Owner | Acceptance Criteria |
|---|---|---|---|---|---|---|
| **T-001** | Inspect environment, initialize `codeguard-ai` repo, Git, and documentation memory scaffold | P0 | **COMPLETED** | None | Orchestrator | Clean repo on `main`, `.gitignore` verified, zero secrets, initial commit created (`8d914ec`) |
| **T-002** | Discuss and approve Decisions `D-001` (Hybrid Colab), `D-002` (Two-tier parser), `D-003` (Dataset protocol), `D-004` (Path & MIT License) | P0 | **COMPLETED** | T-001 | User + Orchestrator | Decisions logged as APPROVED in `DECISION_LOG.md`; `LICENSE` added; `BLK-001` resolved |
| **T-003** | Conduct literature & prior-art review (incl. BugPrioritizeAI, TCP, JIT defect prediction, flaky tests, calibration) and author `docs/RESEARCH_BACKGROUND.md` | P0 | **COMPLETED** | T-001 | Orchestrator | Primary citations verified; BugPrioritizeAI & prior-art gap matrix documented |
| **T-004** | Inspect Defects4J, FlakeFlagger, IDoFT, BugSwarm (licenses, schemas, record counts, sizes, limitations) and author `docs/DATASETS.md` | P0 | **COMPLETED** | T-002 (D-001) | Orchestrator | Verified inspection report for all 4 datasets; BugSwarm Docker/API constraints documented |
| **T-005** | Define leak-free temporal & cross-project validation protocol, baseline specs, and author `docs/EXPERIMENTS.md` | P0 | NOT STARTED | T-002 (D-003), T-003, T-004 | ML Engineer + Research | Written split rules, feature leakage guards, baselines, metrics, and budget thresholds |
| **T-006** | Configure approved local Python venv (outside OneDrive) + Google Colab extractor workflow and update `docs/SETUP_GUIDE.md` & `pyproject.toml` | P0 | NOT STARTED | T-002 (D-001, D-002) | Backend / Setup | Reproducible external venv running `pytest` cleanly; verified dependency pins |
| **T-007** | Implement `repository_analyzer/` (Git diff, `tree-sitter-java` AST, NetworkX dependency graph, test/JaCoCo mapper) + unit tests | P1 | NOT STARTED | T-002 (D-002), T-006 | Backend / Analyzer | Verified method-level diff + test mapping on sample Java repo; unit tests pass |
| **T-008** | Implement benchmark dataset extraction/loaders + baseline change-risk and test-prioritisation models | P1 | NOT STARTED | T-004, T-005, T-007 | ML Engineer | Reproducible baseline metrics logged in `EXPERIMENT_LOG.md` |
| **T-009** | Implement calibrated Change-Risk (`R(c)`) & Test-Reliability (`Q(t)`) ML pipelines and author `docs/ML_METHODOLOGY.md` | P1 | NOT STARTED | T-005, T-008 | ML Engineer | Temporal/project-held-out metrics + calibration curves verified; zero leakage check |
| **T-010** | Implement reliability-aware prioritisation approaches, ablations, and budget evaluation (10%, 25%, 50%) + `docs/EVALUATION_RESULTS.md` | P1 | NOT STARTED | T-009 | ML Engineer | Verified comparison vs. random, history, coverage, impact, learned ranker baselines |
| **T-011** | Implement failure analysis classifier & explainability module (feature attributions, SHAP, evidence summaries) | P1 | NOT STARTED | T-009, T-010 | ML Engineer | Verified outputs with calibrated confidence and selective rerun recommendations |
| **T-012** | Build FastAPI backend, schemas, persistence layer, and API/DB tests | P1 | NOT STARTED | T-007, T-010, T-011 | Backend Engineer | Documented endpoints in `API_DOCUMENTATION.md`; tests pass |
| **T-013** | Build React + TypeScript interactive dashboard (`frontend/`) and UI verification | P1 | NOT STARTED | T-012 | Frontend Engineer | Interactive views for risk, prioritised tests, reliability, failure analysis, evidence |
| **T-014** | Build GitHub Actions workflow (`github_action/`), local non-PR demo, and real-repository validation | P1 | NOT STARTED | T-012, T-013 | Backend + QA | Local demo & CI action run verified end-to-end |
| **T-015** | Final evaluation audit, documentation sync, architecture diagram, demo, and final code review | P1 | NOT STARTED | T-010–T-014 | Orchestrator + QA | All docs reconciled with code/tests; reproducible final release |
