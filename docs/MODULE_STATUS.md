# Module Status

| Module | Path | Status | Implemented Functionality | Missing Functionality | Verification State | Dependencies | Known Issues |
|---|---|---|---|---|---|---|---|
| Repository Analyser | `repository_analyzer/` | NOT STARTED | Boundary `README.md` only | Diff extraction, Java AST, dependency graph, test mapper | None | Decision `D-002` | None |
| Change-Risk Engine | `ml/` (`change_risk/`) | NOT STARTED | Boundary `README.md` only | Feature extraction, baselines, ML models, calibration | None | `repository_analyzer/`, `benchmark/`, `D-003` | None |
| Test-Reliability Engine | `ml/` (`test_reliability/`) | NOT STARTED | Boundary `README.md` only | Reliability features, probabilistic models, calibration | None | `benchmark/`, `D-003` | None |
| Test-Ranking Engine | `ml/` (`test_ranking/`) | NOT STARTED | Boundary `README.md` only | Heuristic baseline, learned rankers, budget cutoffs | None | Risk, Reliability, Relevance | None |
| Failure Analysis | `ml/` (`failure_analysis/`) | NOT STARTED | Boundary `README.md` only | 4-way classification, selective rerun logic | None | Risk, Reliability, test results | None |
| Explainability | `ml/` (`explainability/`) | NOT STARTED | Boundary `README.md` only | Feature importance, SHAP, evidence formatting | None | Trained ML models | None |
| Benchmark & Evaluation | `benchmark/` | NOT STARTED | Boundary `README.md` only | Dataset adapters, splitters, metrics | None | `D-001`, `D-003`, `DATASETS.md` | None |
| Backend | `backend/` | NOT STARTED | Boundary `README.md` only | FastAPI routes, schemas, DB persistence | None | Core ML & analyzer contracts | None |
| Frontend | `frontend/` | NOT STARTED | Boundary `README.md` only | React + TS dashboard & visualizations | None | Backend API | None |
| CI Integration | `github_action/` | NOT STARTED | Boundary `README.md` only | GitHub Action workflow, local non-PR runner | None | Backend / CLI pipeline | None |
