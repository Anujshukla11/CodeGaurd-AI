# Project Status

- **Last Updated:** 2026-12-18
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 1–2 — Research & Foundation (Milestone **M1 COMPLETED**) $\rightarrow$ transitioning to **M2 (Weeks 3–4: Repository Analysis & Baselines)**.
- **Current Milestone:** **M1 COMPLETED** (`T-001`–`T-006` completed & verified). Next up: **M2** (`T-007`: `repository_analyzer/`, `T-008`: FlakeFlagger reliability baseline + Colab Defects4J pilot extraction).
- **Overall Completion Estimate:** 1 of 7 milestones completed (M1 Foundation complete; zero application modules implemented yet).

## Component Status Summary

- **Completed (M1):** Repo scaffold, MIT `LICENSE`, approved decisions `D-000`–`D-004`, literature review ([RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md)), dataset inspection ([DATASETS.md](DATASETS.md)), experimental protocol ([EXPERIMENTS.md](EXPERIMENTS.md)), external Python `.venv` + pinned deps + smoke tests, and Google Colab Defects4J pilot extractor notebook.
- **Next Up (M2):**
  1. `T-007`: Implement `repository_analyzer/` (`git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`) + unit tests locally in Python.
  2. `T-008`: Download FlakeFlagger summary CSVs (`9.91 MB`) into external `DATA_DIR` for immediate local `Q(t)` baseline (`EXP-Q`), while running the Colab Defects4J pilot notebook (`benchmark/colab/defects4j_pilot_colab.ipynb`).
- **Active Blockers:** None.

See [DECISION_LOG.md](DECISION_LOG.md), [TASKS.md](TASKS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
