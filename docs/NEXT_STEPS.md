# Next Steps

## Immediate Priority Tasks

1. **`T-005`: Design & Lock Experimental Protocol (`docs/EXPERIMENTS.md`)**
   - Define exact leakage-free split rules: **chronological/project-held-out** validation for Change-Risk $R(c)$, **project-held-out (`GroupKFold`)** across FlakeFlagger's 24 projects for Test-Reliability $Q(t)$, and real Defects4J + **explicitly labeled semi-synthetic flakiness-injection** evaluation for $P(t, c)$ across 10%, 25%, and 50% execution budgets.
   - Specify exact baseline comparators (Random, Historical-Failure, Static-Impact, Coverage/Additional-Coverage, $P(t,c)$ heuristic, and learned ranker) and statistical significance tests.
2. **`T-006`: Local External Python Environment & Colab Extraction Plan**
   - Propose and install minimal verified dependencies (`gitpython`, `tree-sitter`, `tree-sitter-java`, `networkx`, `pandas`, `scikit-learn`, `pytest`, etc.) into a `.venv` placed **outside OneDrive** (respecting `5.59 GB` free space), and prepare the Google Colab Defects4J v3.0.1 extraction script.

### Prerequisites
- Completed (`T-001`–`T-004`).

### Verification Requirements
- Ensure `EXPERIMENTS.md` has zero look-ahead leakage paths and separates real vs. semi-synthetic metrics explicitly.
- Verify `pytest` runs cleanly in the external virtual environment and update `docs/SETUP_GUIDE.md`.
