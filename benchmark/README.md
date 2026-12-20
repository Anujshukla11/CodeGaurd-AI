# `benchmark/`

**Status:** IN PROGRESS (`T-008`, 2026-12-20)

Implemented components:
- `colab/` — Google Colab extractor (`defects4j_pilot_colab.ipynb`) and bridge guide for Defects4J `v3.0.1`
- `flakeflagger/` — Validated loader (`loader.py`) for `processed_data.csv` (`22,236` tests, `24` projects, `811` flaky) aligned with `test_results.csv`
- `tests/` — Unit tests for dataset loading, feature subsets, and schema validation

Planned submodules:
- `defects4j/` — Loader/feature builder for Colab-exported Defects4J tables (`T-008b`)
- `idoft/` — Auxiliary category validation loader
- `preprocessing/` & `evaluation/` — Shared ranking & budget evaluators
