# Next Steps

## Immediate Next Actions

1. **Finish Colab Cell 4 & Download Exports:** Once `defects4j_trace_extractor.ipynb` Cell 4 saves `traces/*.parquet` in `MyDrive/codeguard_data/defects4j/traces/`, zip & download `metadata_full/` and `traces/` into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
2. **Run Real Experiments (`EXP-R-001` & `EXP-P-001`):**
   - Feed extracted commits into `ml/change_risk/` for chronological & cross-project Change-Risk evaluation (`EXP-R-001`).
   - Feed extracted bug traces + FlakeFlagger $Q(t)$ + `repository_analyzer` relevance $I(t, c)$ into `ml/test_ranking/` and `benchmark/evaluation/` for 10%/25%/50% budget evaluation & ablation studies (`EXP-P-REAL` & `[SIMULATED JOINT]` `EXP-P-SIM`).

### Verification Requirements
- Log all real and `[SIMULATED JOINT]` runs separately in `EXPERIMENT_LOG.md`.
