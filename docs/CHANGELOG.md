# Changelog

All notable changes to architecture, APIs, models, dependencies, data processing, or documentation will be recorded here.

## [Unreleased] — 2026-12-18

### Added
- Initial `codeguard-ai` repository scaffold and Git initialization on `main` (`8d914ec`).
- Root configuration templates (`.gitignore`, `.env.example`, `pyproject.toml`, `requirements.txt`, `README.md`).
- Top-level module boundary `README.md` files (`repository_analyzer/`, `ml/`, `benchmark/`, `backend/`, `frontend/`, `github_action/`, `experiments/`, `scripts/`, `docker/`, `tests/`).
- Initial research, architecture, and project-memory documentation suite in `docs/`.
- Root `LICENSE` (MIT License).
- Literature and prior-art review in `docs/RESEARCH_BACKGROUND.md` (`T-003`).
- Verified dataset inspection and compatibility report in `docs/DATASETS.md` (`T-004`).

### Changed
- Approved and logged `D-001` (Hybrid Local Windows + Google Colab), `D-002` (Two-tier `tree-sitter-java` + optional JaCoCo/Surefire XML), `D-003` (Decoupled evaluation + labeled semi-synthetic joint benchmark), and `D-004` (Workspace location + MIT License); resolved `BLK-001`.
- Deferred BugSwarm for core experiments after verifying Docker requirements and API unreachability (`T-004`).
