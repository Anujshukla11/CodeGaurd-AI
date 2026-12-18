# Next Steps

## Immediate Parallel Fast-Path Plan (Entering Milestone M2)

Milestone **M1** is complete. To move ahead fastest without waiting on slow Java compilations:

1. **Local Engineering (`T-007` — Ready Now):** Implement `repository_analyzer/` (`git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py` + unit tests) using `GitPython`, `tree-sitter-java`, and `NetworkX`.
2. **Local ML Baseline (`T-008a` — Ready Now, No Colab Needed):** Download FlakeFlagger's `9.91 MB` summary CSVs into `%LOCALAPPDATA%\codeguard-ai\data\` and run the first leak-free `GroupKFold` reliability baseline (`EXP-Q`).
3. **Google Colab Extraction (`T-008b` — User Runs in Browser):** Upload [defects4j_pilot_colab.ipynb](../benchmark/colab/defects4j_pilot_colab.ipynb) to Google Colab, mount Google Drive, and export the Defects4J `v3.0.1` metadata CSVs + pilot `Lang` Parquet table to `MyDrive/codeguard_data/defects4j/`.

### Prerequisites
- All M1 tasks (`T-001`–`T-006`) completed.

### Verification Requirements
- All `repository_analyzer/` modules require unit tests passing via external `.venv` `pytest`.
- FlakeFlagger baseline must verify strict `project` group isolation (`GroupKFold`) and log raw metrics in `EXPERIMENT_LOG.md`.
