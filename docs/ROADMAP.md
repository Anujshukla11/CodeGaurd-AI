# 12-Week Project Roadmap

> **Current Phase:** Week 1 — Repository Initialization & Foundation.

This roadmap preserves the full 12-week engineering and research scope. Adjustments require documented evidence and project owner approval.

| Weeks | Phase | Core Objectives | Key Deliverables | Status |
|---|---|---|---|---|
| **1–2** | Research & Foundation | Literature review (incl. BugPrioritizeAI), dataset inspection (Defects4J, FlakeFlagger, IDoFT, BugSwarm), research protocol, repository scaffold, architecture & environment decisions | Project scaffold, `RESEARCH_BACKGROUND.md`, `DATASETS.md`, approved `D-001`–`D-003`, dev environment | **IN PROGRESS** |
| **3–4** | Repository Analysis & Baselines | Git diff extraction, Java parsing, method-level analysis, dependency graph, test mapping, initial change-risk & test-prioritisation baselines | Working `repository_analyzer/`, baseline experiments, unit tests | NOT STARTED |
| **5–6** | ML Models | Feature engineering, change-risk prediction, test-reliability prediction, model comparison, probability calibration, initial validation | `change_risk/`, `test_reliability/`, `ML_METHODOLOGY.md`, `EXPERIMENT_LOG.md` | NOT STARTED |
| **7–8** | Reliability-Aware Prioritisation | Combine risk, relevance, reliability, cost; compare heuristics vs. baselines vs. learned rankers; run ablations & budget evaluations (10%, 25%, 50%) | `test_ranking/`, `EXPERIMENTS.md`, `EVALUATION_RESULTS.md`, end-to-end ML prototype | NOT STARTED |
| **9–10** | Product Development | FastAPI backend, persistent storage, React + TypeScript dashboard, failure analysis, explainability views, integration tests | `backend/`, `frontend/`, `failure_analysis/`, `explainability/`, API & UI tests | NOT STARTED |
| **11** | CI Integration | GitHub Actions workflow, local demo without live PR, validation on selected real repository, reproducibility checks | `github_action/`, end-to-end verification, `REPRODUCIBILITY.md` | NOT STARTED |
| **12** | Finalisation | Final evaluation, research report, architecture diagram, technical docs, demo, final code review, verified project summary | Complete docs, tagged release, reproducible artifact package | NOT STARTED |

## Detailed Milestone Tracking

See [MILESTONES.md](MILESTONES.md) and [TASKS.md](TASKS.md) for acceptance criteria and live progress.
