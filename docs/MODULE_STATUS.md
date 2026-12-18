# Module Status

| Module | Path | Status | Implemented Functionality | Missing Functionality | Verification State | Dependencies | Known Issues |
|---|---|---|---|---|---|---|---|
| Repository Analyser | `repository_analyzer/` | **IMPLEMENTED** | Git diff extraction, leak-safe history query, `tree-sitter-java` AST & complexity parser, `NetworkX` dependency graph, two-tier static + JaCoCo/Surefire test mapper | Optional Maven build runner (not needed for static/XML pipeline) | **11/11 tests passing** (`pytest -v`) | `D-002` | Static call matching without JaCoCo is syntax-level |
| Change-Risk Engine | `ml/` (`change_risk/`) | NOT STARTED | Boundary `README.md` only | Feature extraction, baselines, ML models, calibration | None | `repository_analyzer/`, Defects4J exports | None |
| Test-Reliability Engine | `ml/` (`test_reliability/`) | NOT STARTED | Boundary `README.md` only | FlakeFlagger loader, `GroupKFold` models, calibration | None | FlakeFlagger CSVs (`T-008a`) | None |
| Test-Ranking Engine | `ml/` (`test_ranking/`) | NOT STARTED | Boundary `README.md` only | Heuristic baseline, learned rankers, budget cutoffs | None | Risk, Reliability, Relevance | None |
| Failure Analysis | `ml/` (`failure_analysis/`) | NOT STARTED | Boundary `README.md` only | 4-way classification, selective rerun logic | None | Risk, Reliability, test results | None |
| Explainability | `ml/` (`explainability/`) | NOT STARTED | Boundary `README.md` only | Feature importance, SHAP, evidence formatting | None | Trained ML models | None |
| Benchmark & Evaluation | `benchmark/` | **IN PROGRESS** | Colab Defects4J `v3.0.1` pilot notebook (`benchmark/colab/`) | FlakeFlagger loader, evaluation metric harness | Notebook JSON & CLI fields verified (live Colab run pending) | `D-001`, `D-003` | BugSwarm deferred |
| Backend | `backend/` | NOT STARTED | Boundary `README.md` only | FastAPI routes, schemas, DB persistence | None | Core ML & analyzer contracts | None |
| Frontend | `frontend/` | NOT STARTED | Boundary `README.md` only | React + TS dashboard & visualizations | None | Backend API | None |
| CI Integration | `github_action/` | NOT STARTED | Boundary `README.md` only | GitHub Action workflow, local non-PR runner | None | Backend / CLI pipeline | None |
