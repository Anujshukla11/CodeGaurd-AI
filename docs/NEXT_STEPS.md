# Next Steps

## Immediate Next Actions

1. **User Step (`T-008b`):** Run the fixed [defects4j_pilot_colab.ipynb](../benchmark/colab/defects4j_pilot_colab.ipynb) in Google Colab and download `metadata/` + `pilot_summary.parquet` into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
2. **Defects4J Integration & Change-Risk Baseline (`T-008b` $\rightarrow$ `T-009`):**
   - Build `benchmark/defects4j/` loader and expand Colab extractor to collect real test execution durations $D(t)$ and commit diff features for pilot projects (`Lang`, `Math`, `Time` / `Cli`).
   - Implement initial Change-Risk $R(c)$ and Test-Prioritisation $P(t, c)$ baselines.
3. **Reliability Refinement (M3 `T-009`):** Investigate LightGBM + vocabulary features or prevalence-aware thresholding to improve `EXP-Q` cross-project F1 above baseline (`0.1484` OOF / `0.1430` PR-AUC).

### Verification Requirements
- All new `benchmark/defects4j/` and `ml/` modules require unit tests verifying zero temporal or project-group leakage.
