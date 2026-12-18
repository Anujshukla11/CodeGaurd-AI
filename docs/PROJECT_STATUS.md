# Project Status

- **Last Updated:** 2026-12-18
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 1–2 — Research & Foundation
- **Current Milestone:** M1 (Weeks 1–2: Literature review, dataset inspection, architecture & environment decisions, research protocol, repository setup)
- **Overall Completion Estimate:** M1 in progress (`T-001`–`T-004` completed; `T-005` protocol design and `T-006` dev environment remaining). Zero production code or ML models implemented yet.

## Component Status Summary

- **Completed:** Project scaffold, Git repo, MIT `LICENSE`, approved decisions `D-000`–`D-004`, initial literature & prior-art review ([RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md)), and candidate dataset inspection ([DATASETS.md](DATASETS.md)).
- **Next In Progress:** Task `T-005` (leak-free temporal/project-held-out experimental protocol & `EXPERIMENTS.md`) and `T-006` (local Python venv outside OneDrive + Google Colab Defects4J template).
- **Not Started:** All functional modules (`repository_analyzer/`, `ml/`, `benchmark/`, `backend/`, `frontend/`, `github_action/`).
- **Active Blockers:** None (`BLK-001` resolved).

## Important Approved Decisions

- **D-001:** Hybrid Local Windows + Google Colab execution.
- **D-002:** Two-Tier `tree-sitter-java` static core + optional `JaCoCo`/`Surefire` XML ingestion.
- **D-003:** Decoupled component evaluation + explicitly labeled controlled semi-synthetic joint benchmark.
- **D-004:** Keep repository in current folder (keeping `.venv` & `DATA_DIR` outside OneDrive) + MIT License.

See [DECISION_LOG.md](DECISION_LOG.md), [TASKS.md](TASKS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
