# Next Steps

## Immediate Next Actions

1. **User Step (Colab Phase-2 Trace Extraction):** Run [defects4j_trace_extractor.ipynb](../benchmark/colab/defects4j_trace_extractor.ipynb) in Google Colab (if your previous `/content/defects4j` session is still open, skip re-cloning and run Cells 1–3 directly) to export pilot commit diffs, pre-fix test checks, and test durations $D(t)$ for `Csv`, `Codec`, `Time`, `Cli`, and `Lang`.
2. **Change-Risk & Prioritisation Baselines (`T-008b` $\rightarrow$ `T-009`):**
   - Load the exported `traces/*.parquet` files on Windows, compute AST/diff/churn features with `repository_analyzer/`, and train/evaluate Change-Risk $R(c)$ (`EXP-R`) and Prioritisation $P(t, c)$ (`EXP-P`).

### Verification Requirements
- All new feature extractors and baselines must enforce strict `t < fixed_timestamp` / `committed_ts` cutoffs and separate pre-existing vs. patch-added tests.
