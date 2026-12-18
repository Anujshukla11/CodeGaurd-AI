# Progress Log

Chronological development history across meaningful work sessions.

---

## Session 2 — 2026-12-18

- **Objective:** Record project owner decisions (`D-001`–`D-004`), add MIT `LICENSE`, conduct literature & prior-art review (`T-003`), and inspect candidate datasets (`T-004`).
- **Work Completed:**
  - Recorded approved decisions `D-001` (Hybrid Local Windows + Google Colab), `D-002` (Two-tier `tree-sitter-java` + optional JaCoCo/Surefire XML), `D-003` (Decoupled evaluation + labeled semi-synthetic joint benchmark), and `D-004` (Keep folder path with external venv/data + MIT License) in [DECISION_LOG.md](DECISION_LOG.md).
  - Created [LICENSE](../LICENSE) (MIT) and resolved `BLK-001` in [BLOCKERS.md](BLOCKERS.md).
  - Verified primary bibliographic references (including **BugPrioritizeAI** / `BugTestRankNet`, *Scientific Reports* Dec 2025, `10.1038/s41598-025-31851-z`, plus Rothermel 2001, Yoo & Harman 2012, Kamei 2013, McIntosh & Kamei 2018, Bell 2018, Lam 2019, Machalica 2019, Alshammari 2021, Parry 2022, Pan 2022, Niculescu-Mizil & Caruana 2005, Guo 2017) and authored [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md).
  - Inspected live metadata from Defects4J (`v3.0.1`), FlakeFlagger (Zenodo `4450723`), IDoFT (`TestingResearchIllinois/idoft`), and BugSwarm (`BugSwarm/bugswarm` + REST API probe), authoring [DATASETS.md](DATASETS.md).
  - Updated `README.md`, `SETUP_GUIDE.md`, `KNOWN_LIMITATIONS.md`, `RISKS.md`, `PROJECT_STATUS.md`, `TASKS.md`, `MILESTONES.md`, `CHANGELOG.md`, `HANDOFF.md`, and `NEXT_STEPS.md`.
- **Tests and Checks Performed:**
  - Python `urllib` API & stream header inspection against Zenodo record `4450723`, GitHub APIs (`rjust/defects4j`, `TestingResearchIllinois/idoft`, `AlshammariA/FlakeFlagger`, `BugSwarm/bugswarm`), and `https://api.bugswarm.org/v1/artifacts`.
- **Actual Results:**
  - Verified Defects4J `v3.0.1` uses **Java 11** (`854` active bugs + `10` deprecated), explicitly excludes flaky tests, and minimizes patches.
  - Verified FlakeFlagger Zenodo `4450723` (`CC BY 4.0`) totals `32.86 GB` overall, while its 3 summary CSVs (`Project_Info.csv`, `test_results.csv`, `test_features.csv`) total only `9.91 MB`.
  - Verified IDoFT has no root `LICENSE` file and contains `8,075` Maven Java rows, `1,029` Gradle Java rows, and `1,618` Python rows (positive-only catalog).
  - Verified BugSwarm requires Docker (incompatible with standard Colab) and `https://api.bugswarm.org/v1/artifacts` refused connection (`WinError 10061`).
- **Decisions Made:** Deferred BugSwarm for core M1–M4 scope; positioned CodeGuard AI relative to BugPrioritizeAI in `RESEARCH_BACKGROUND.md`.
- **Next Actions:** Author `docs/EXPERIMENTS.md` (`T-005`) to lock leak-free splits, baselines, metrics, and semi-synthetic injection design, then set up the external Python virtual environment + Google Colab workflow (`T-006`).

---

## Session 1 — 2026-12-18

- **Objective:** Inspect the development environment, establish the `codeguard-ai` repository scaffold, initialize Git, and create the core documentation and agentic project-memory system.
- **Work Completed:**
  - Inspected `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI` (verified empty prior to setup), Git config, Python/Java/Node/WSL toolchains, and filesystem capacity.
  - Created `codeguard-ai` root directory and initialized Git on branch `main`.
  - Created `.gitignore`, `.env.example`, minimal `pyproject.toml`, `requirements.txt` template, root `README.md`, 10 top-level component `README.md` boundaries, and 29 documents in `docs/`.
- **Tests and Checks Performed:** Environment inspection commands, `.gitignore` behavior check, `git status` verification, secret/large-file scan, and initial commit `8d914ec` (`chore: initialize CodeGuard AI project scaffold`).
- **Actual Results:** Verified clean repository state with zero secrets or large files; `C:` drive has only `5.59 GB` free and workspace resides inside OneDrive.
- **Problems Encountered:** Tight local disk (`5.59 GB`), OneDrive path, JDK 25 only (`D-001`–`D-003` opened).
- **Decisions Made:** Approved `D-000`; framed `D-001`, `D-002`, and `D-003`.
- **Next Actions:** Review and approve `D-001`–`D-003` with the user.
