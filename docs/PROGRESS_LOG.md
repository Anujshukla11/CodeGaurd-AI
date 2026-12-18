# Progress Log

Chronological development history across meaningful work sessions.

---

## Session 3 — 2026-12-18

- **Objective:** Complete Milestone M1 (`T-005` experimental protocol & `T-006` external Python environment + Google Colab Defects4J pilot bridge).
- **Work Completed:**
  - Authored [EXPERIMENTS.md](EXPERIMENTS.md) defining leak-free chronological and `GroupKFold` project-held-out splits, baseline comparators, 10%/25%/50% budget metrics, ablations, and `[SIMULATED JOINT]` labeling rules (`T-005`).
  - Created external Python `3.10.5` virtual environment at `%LOCALAPPDATA%\codeguard-ai\venv` and data directory `%LOCALAPPDATA%\codeguard-ai\data` outside OneDrive.
  - Installed and pinned lean M1–M2 dependencies (`pyproject.toml`, `requirements.txt`): `gitpython==3.2.1`, `tree-sitter==0.26.1`, `tree-sitter-java==0.23.5`, `networkx==3.4.2`, `numpy==2.2.6`, `pandas==2.3.3`, `pyarrow==25.0.1`, `scikit-learn==1.7.2`, `scipy==1.15.3`, `pyyaml==6.0.5`, `pytest==9.2.0`.
  - Added `tests/test_environment_smoke.py` and Google Colab extractor template (`benchmark/colab/defects4j_pilot_colab.ipynb`, `benchmark/colab/README.md`).
  - Updated `SETUP_GUIDE.md`, `TESTING.md`, `REPRODUCIBILITY.md`, `PROJECT_STATUS.md`, `TASKS.md`, `MILESTONES.md`, `CHANGELOG.md`, `HANDOFF.md`, and `NEXT_STEPS.md`.
- **Tests and Checks Performed:**
  - Ran `pytest -v` in external `.venv` (`2 passed in 2.79s`).
  - Validated `defects4j_pilot_colab.ipynb` JSON structure (`6` cells, `nbformat 4`).
  - Verified exact `defects4j query` field names against `rjust/defects4j v3.0.1` (`d4j-query`, `Query.pm`, `Constants.pm`).
  - Verified remaining `C:` disk space after install: `5.20 GB` free.
- **Decisions Made:** Kept M1–M2 dependencies minimal (deferring `lightgbm`, `shap`, `fastapi`, `react` deps until their respective phases).
- **Next Actions:** Start **M2**: implement `repository_analyzer/` locally (`T-007`) and run FlakeFlagger local `EXP-Q` baseline + Colab Defects4J pilot extraction (`T-008`).

---

## Session 2 — 2026-12-18

- **Objective:** Record project owner decisions (`D-001`–`D-004`), add MIT `LICENSE`, conduct literature & prior-art review (`T-003`), and inspect candidate datasets (`T-004`).
- **Work Completed:**
  - Recorded `D-001`–`D-004` in [DECISION_LOG.md](DECISION_LOG.md), created [LICENSE](../LICENSE), and resolved `BLK-001`.
  - Authored [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md) and [DATASETS.md](DATASETS.md); committed in `948d46f`, `d3b3c21`, `295f035`.

---

## Session 1 — 2026-12-18

- **Objective:** Inspect environment, initialize `codeguard-ai` repository scaffold, Git repo, and core documentation memory suite.
- **Work Completed:** Initialized `main` and created initial 44 scaffold files (`8d914ec`).
