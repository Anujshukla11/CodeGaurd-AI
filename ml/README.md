# `ml/`

**Status:** IN PROGRESS (`2026-12-20`)

Implemented components:
- `common/` — Shared discrimination and calibration metrics (`PR-AUC`, `ROC-AUC`, `Brier score`, `ECE`, reliability diagram bins, OOF F1 threshold tuning)
- `test_reliability/` — Leak-free `GroupKFold` trainer, Platt/Isotonic calibration, and `ReliabilityModelBundle` (`Q(t) = 1 - P(flaky)`)
- `change_risk/` — Leak-free Git diff + chronological history feature builder (`features.py`) and temporal / cross-project risk models (`pipeline.py`)
- `test_ranking/` — Reliability-aware, cost-sensitive test prioritisation strategies, ablation variants, and `LearnedTestRanker`
- `tests/` — Unit tests covering calibration metrics, group/temporal leakage prevention, and ranking strategies

Planned submodules:
- `failure_analysis/` — Evidence-backed 4-way failure categorisation & selective rerun logic
- `explainability/` — Feature attributions, SHAP, and evidence summaries
