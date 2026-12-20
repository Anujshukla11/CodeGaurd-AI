# `benchmark/`

**Status:** IN PROGRESS (`T-008`, 2026-12-20)

Implemented components:
- `colab/` — Google Colab extractors (`defects4j_pilot_colab.ipynb` & `defects4j_trace_extractor.ipynb`) for Defects4J `v3.0.1`
- `flakeflagger/` — Validated loader (`loader.py`) for `processed_data.csv` (`22,236` tests, `24` projects, `811` flaky) aligned with `test_results.csv`
- `defects4j/` — Validated loader (`loader.py`) for `17` Defects4J metadata CSVs (`854` active bugs) and `pilot_summary.parquet`
- `tests/` — Unit tests for dataset loading, chronological ordering, feature subsets, and schema validation

Planned submodules:
- `defects4j/` trace & commit-diff parser (after Phase-2 Colab run)
- `idoft/` — Auxiliary category validation loader
- `preprocessing/` & `evaluation/` — Shared ranking & budget evaluators
