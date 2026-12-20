# Changelog

All notable changes to architecture, APIs, models, dependencies, data processing, or documentation will be recorded here.

## [Unreleased] — 2026-12-18

### Added
- Initial `codeguard-ai` repository scaffold and Git initialization on `main` (`8d914ec`).
- Root configuration templates, `LICENSE` (MIT), and core documentation suite.
- Literature review (`docs/RESEARCH_BACKGROUND.md`) and dataset inspection (`docs/DATASETS.md`).
- Experimental protocol (`docs/EXPERIMENTS.md`) covering temporal/project-held-out splits, budgets, ablations, and `[SIMULATED JOINT]` rules.
- Google Colab Defects4J `v3.0.1` pilot notebook (`benchmark/colab/defects4j_pilot_colab.ipynb`) and bridge guide (`benchmark/colab/README.md`).
- Environment smoke tests (`tests/test_environment_smoke.py`).
- Component 1 (`repository_analyzer/`): `models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, and 11 unit/integration tests (`T-007`).
- Shared ML calibration metrics (`ml/common/metrics.py`), FlakeFlagger dataset loader (`benchmark/flakeflagger/loader.py`), leak-free `GroupKFold` reliability pipeline (`ml/test_reliability/pipeline.py`), `EXP-Q-001` config/runner/results, and `DATA_DICTIONARY.md` (`T-008a`).
- Fixed Java 11 `PATH` ordering in `benchmark/colab/defects4j_pilot_colab.ipynb`.
- Defects4J metadata loader (`benchmark/defects4j/loader.py`), unit tests, and Phase-2 Colab trace/duration extractor (`benchmark/colab/defects4j_trace_extractor.ipynb`).
- Prioritisation & budget evaluation suite (`benchmark/evaluation/`), leak-free Change-Risk features & pipelines (`ml/change_risk/`), and cost-sensitive reliability-aware test ranker (`ml/test_ranking/`).

### Changed
- Approved and logged `D-001`–`D-004`; resolved `BLK-001`; deferred BugSwarm (`T-004`).
- Pinned core M1–M2 Python dependencies in `pyproject.toml` and `requirements.txt`; verified external `.venv` setup (`SETUP_GUIDE.md`, `REPRODUCIBILITY.md`, `TESTING.md`).
