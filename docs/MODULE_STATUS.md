# Module Status

| Module | Path | Status | Implemented Functionality | Missing Functionality | Verification State | Dependencies | Known Issues |
|---|---|---|---|---|---|---|---|
| Repository Analyser | `repository_analyzer/` | **IMPLEMENTED** | Git diff extraction, leak-safe history query, `tree-sitter-java` AST & complexity parser, `NetworkX` dependency graph, two-tier static + JaCoCo/Surefire test mapper | Optional Maven build runner | **11/11 tests passing** (`pytest -v`) | `D-002` | Static call matching without JaCoCo is syntax-level |
| Change-Risk Engine | `ml/` (`change_risk/`) | NOT STARTED | Boundary `README.md` only | Feature extraction, baselines, ML models, calibration | None | `repository_analyzer/`, Defects4J exports (`T-008b`) | None |
| Test-Reliability Engine | `ml/` (`test_reliability/`) | **BASELINE IMPLEMENTED** | `GroupKFold` trainer, Platt/Isotonic calibration, `ReliabilityModelBundle`, `EXP-Q-001` benchmark | Vocabulary/LightGBM tuning, per-project threshold analysis | **3/3 unit tests passing**; `EXP-Q-001` verified (`FoldMean PR-AUC=0.1430`) | `ml/common/`, `benchmark/flakeflagger/` | Cross-project F1 low under heterogeneous base rates |
| Shared ML Metrics | `ml/common/` | **IMPLEMENTED** | PR-AUC, ROC-AUC, Brier score, ECE, reliability diagram bins, OOF F1 threshold tuning | Multi-class ECE / failure-analysis helpers | **3/3 unit tests passing** | None | None |
| Test-Ranking Engine | `ml/` (`test_ranking/`) | NOT STARTED | Boundary `README.md` only | Heuristic baseline, learned rankers, budget cutoffs | None | Risk, Reliability, Relevance | None |
| Failure Analysis | `ml/` (`failure_analysis/`) | NOT STARTED | Boundary `README.md` only | 4-way classification, selective rerun logic | None | Risk, Reliability, test results | None |
| Explainability | `ml/` (`explainability/`) | NOT STARTED | Boundary `README.md` only | Feature importance, SHAP, evidence formatting | None | Trained ML models | None |
| Benchmark & Evaluation | `benchmark/` | **IN PROGRESS** | Colab Defects4J `v3.0.1` pilot & Phase-2 trace notebooks (`benchmark/colab/`), FlakeFlagger loader (`benchmark/flakeflagger/`), Defects4J metadata loader (`benchmark/defects4j/`) | Trace/duration ingestion (`T-008b`), prioritization/budget evaluator | **4/4 loader tests passing** (`2` FlakeFlagger + `2` Defects4J); 854 metadata rows unpacked & verified | `D-001`, `D-003` | Phase-2 trace Colab run pending |
| Backend | `backend/` | NOT STARTED | Boundary `README.md` only | FastAPI routes, schemas, DB persistence | None | Core ML & analyzer contracts | None |
| Frontend | `frontend/` | NOT STARTED | Boundary `README.md` only | React + TS dashboard & visualizations | None | Backend API | None |
| CI Integration | `github_action/` | NOT STARTED | Boundary `README.md` only | GitHub Action workflow, local non-PR runner | None | Backend / CLI pipeline | None |
