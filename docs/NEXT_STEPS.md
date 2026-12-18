# Next Steps

## Immediate Parallel Plan (`T-008`)

1. **Local Fast Track (`T-008a` — Can Run Right Now):**
   - Download FlakeFlagger's 3 summary CSVs (`Project_Info.csv`, `test_results.csv`, `test_features.csv` — `9.91 MB` total) into `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger\`.
   - Build `benchmark/flakeflagger/` loader + `ml/test_reliability/` baseline (`LogisticRegression` + `RandomForest` with strict `GroupKFold` by `project` and calibration evaluation) and log `EXP-Q-001` in `EXPERIMENT_LOG.md`.
2. **Colab Sync (`T-008b` — When Your Colab Notebook Finishes):**
   - Download `metadata/*.csv` and `pilot_summary.parquet` from Google Drive (`MyDrive/codeguard_data/defects4j/`) into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
   - Inspect schemas and build `benchmark/defects4j/` + initial Change-Risk (`EXP-R`) and Test-Prioritisation (`EXP-P`) baselines.

### Verification Requirements
- All `ml/` and `benchmark/` code requires unit tests verifying zero group/temporal leakage before marking `T-008` complete.
