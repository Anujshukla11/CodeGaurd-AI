# Reproducibility Guide

> **Status:** Core M1–M2 environment dependencies pinned and verified (`2026-12-18`). Experiment scripts and configurations pending `T-008`.

## Software & Environment Versions (Verified 2026-12-18)

- **Local OS:** Windows
- **Python:** `3.10.5` (`%LOCALAPPDATA%\codeguard-ai\venv`)
- **Pinned M1–M2 Python Packages (`requirements.txt`):**
  - `gitpython==3.2.1`
  - `tree-sitter==0.26.1`, `tree-sitter-java==0.23.5`
  - `networkx==3.4.2`
  - `numpy==2.2.6`, `pandas==2.3.3`, `pyarrow==25.0.1`, `scipy==1.15.3`, `scikit-learn==1.7.2`
  - `pyyaml==6.0.5`, `pytest==9.2.0`
- **Colab Benchmark Target:** Defects4J tag `v3.0.1` on Linux with OpenJDK `11`, `TZ=America/Los_Angeles`.
- **Node.js / npm:** `v22.17.0` / `10.9.2` (for Week 9–10 frontend).
- **Default Experiment Seed:** `42` (see `.env.example`).

## Reproducibility Rules

1. Keep exact library pins synchronized across `pyproject.toml` and `requirements.txt`.
2. Record dataset snapshot versions (`v3.0.1`, Zenodo `4450723`, IDoFT commit SHA) in `DATASETS.md` / `EXPERIMENT_LOG.md`.
3. Save experiment hyperparameters under `experiments/configurations/` and log exact CLI commands in `EXPERIMENT_LOG.md`.
4. Separate real benchmark runs from explicitly labeled `[SIMULATED JOINT]` runs.
