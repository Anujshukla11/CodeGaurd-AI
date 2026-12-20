# `ml/`

**Status:** IN PROGRESS (`T-008a`, 2026-12-20)

Implemented components:
- `common/` — Shared discrimination and calibration metrics (`PR-AUC`, `ROC-AUC`, `Brier score`, `ECE`, reliability diagram bins, OOF F1 threshold tuning)
- `test_reliability/` — Leak-free `GroupKFold` trainer, Platt/Isotonic calibration, and `ReliabilityModelBundle` (`Q(t) = 1 - P(flaky)`)
- `tests/` — Unit tests for calibration metrics and group-isolated reliability pipelines

Planned submodules:
- `change_risk/` — Defect-risk prediction $R(c)$ and calibration
- `test_ranking/` — Prioritisation heuristics and learned rankers $P(t, c)$
- `failure_analysis/` — Evidence-backed failure categorisation & selective rerun logic
- `explainability/` — Feature attributions, SHAP, and evidence summaries
