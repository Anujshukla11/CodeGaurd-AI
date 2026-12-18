# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Weeks 1–2 (Research & Foundation), completing Milestone M1 (`T-005` Research/Experiment Protocol and `T-006` Dev Environment Setup).

## 2. Completed Work
- Initialized `codeguard-ai/` Git repository on `main` (`8d914ec`).
- Added MIT `LICENSE` and logged approved decisions `D-000`–`D-004` in [DECISION_LOG.md](DECISION_LOG.md).
- Completed literature & prior-art review (`T-003`) in [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md).
- Completed candidate dataset inspection (`T-004`) in [DATASETS.md](DATASETS.md).

## 3. Current Task & Exact Status
- **Just Completed:** `T-002`, `T-003`, `T-004`.
- **Next Up:** `T-005` (author `docs/EXPERIMENTS.md` defining temporal/project-held-out splits, leakage guards, baselines, metrics, and semi-synthetic reliability-injection protocol) and `T-006` (create local Python `.venv` outside OneDrive + verify packages + draft Google Colab Defects4J extraction setup).
- **Implementation Status:** Zero code modules implemented yet.

## 4. Important Files & Locations
- Project root: `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`
- Research & Datasets: [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md), [DATASETS.md](DATASETS.md), [RESEARCH_QUESTIONS.md](RESEARCH_QUESTIONS.md)
- Governance & Status: [PROJECT_STATUS.md](PROJECT_STATUS.md), [TASKS.md](TASKS.md), [DECISION_LOG.md](DECISION_LOG.md), [RISKS.md](RISKS.md), [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)

## 5. Relevant Architectural Decisions
- **D-001:** Hybrid Local Windows + Google Colab (Defects4J v3.0.1 extraction runs on Colab; compact tables come back locally).
- **D-002:** Two-tier `tree-sitter-java` static core + optional JaCoCo/Surefire XML ingestion.
- **D-003:** Decoupled component evaluation + explicitly labeled semi-synthetic joint prioritization simulation.
- **D-004:** Keep repo in OneDrive folder; place Python `.venv` and `DATA_DIR` outside OneDrive; MIT License.

## 6. Commands Executed
- Verified live dataset metadata from Zenodo (`4450723`), GitHub (`rjust/defects4j`, `TestingResearchIllinois/idoft`, `AlshammariA/FlakeFlagger`, `BugSwarm/bugswarm`), and `api.bugswarm.org`.
- Verified Git history and clean working tree.

## 7. Test Results
- No unit/integration tests run yet (no functional code modules created yet).

## 8. Known Issues & Blockers
- **Active Blockers:** None (`BLK-001` resolved).
- **Operational Constraints:** `5.59 GB` free on `C:`, OneDrive workspace path, BugSwarm deferred due to Docker + `api.bugswarm.org` connection refusal.

## 9. Constraints (Do Not Change Without Approval)
- Do not download FlakeFlagger's `32.86 GB` `.tgz` logs onto `C:`—only fetch the 3 summary CSVs (`9.91 MB`) into a non-OneDrive `DATA_DIR`.
- Do not create `.venv/` inside the OneDrive project directory.
- Do not merge Defects4J, FlakeFlagger, and IDoFT labels as joint real observations.
- Do not create remote GitHub repos or push without explicit approval.

## 10. Recommended Next Action
Run `T-005` (write `docs/EXPERIMENTS.md` locking temporal/project-held-out validation splits, baseline formulas, metrics, and controlled flakiness-injection parameters) and `T-006` (set up external Python virtual environment + pin core dependencies + verify `pytest`), with project owner review of the experimental plan before coding `repository_analyzer/`.
