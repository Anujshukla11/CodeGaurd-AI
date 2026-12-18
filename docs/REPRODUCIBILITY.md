# Reproducibility Guide

> **Status:** PENDING experimental pipelines. Baseline environment facts recorded below.

## Software & Environment Versions (Verified 2026-12-18)

- **OS:** Windows
- **Python:** `3.10.5`
- **Java:** JDK `25.0.2` (benchmark JDK requirements pending `D-001`)
- **Node.js / npm:** `v22.17.0` / `10.9.2`
- **Git:** `2.49.0.windows.1`
- **Default Experiment Seed:** `42` (see `.env.example`)

## Reproducibility Rules

1. Pin exact library versions once dependencies are approved (`pyproject.toml` / lockfile).
2. Record dataset snapshot versions, commit hashes, or Zenodo record IDs in `DATASETS.md`.
3. Save experiment hyperparameters under `experiments/configurations/` and log exact CLI commands in `EXPERIMENT_LOG.md`.
4. Document any nondeterminism (hardware parallelism, OS timing variance in test duration) honestly.
