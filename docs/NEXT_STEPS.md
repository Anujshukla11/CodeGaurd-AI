# Next Steps

## Immediate Next Actions (`M3` Kickoff — Weeks 5–6)

1. **Refine Change-Risk (`R(c)`) & Test-Reliability (`Q(t)`) (`T-009` + `ML_METHODOLOGY.md`):**
   - Replace sampled commit-history counters in `ml/change_risk/` with full upstream Git log file history (strictly `< committed_ts`), evaluate **per-project** chronological splits alongside pooled chronological runs, and test **component/file-level risk** to overcome single-PR scalar `R(c)` invariance.
   - Explore LightGBM / vocabulary + prevalence-regime calibration for `Q(t)` on FlakeFlagger (`EXP-Q-002`).
2. **Deepen Prioritisation & Statistical Validation (`T-010`):**
   - Add paired Wilcoxon signed-rank tests + bootstrap confidence intervals across the `141` bugs (and optionally extract additional Defects4J projects beyond the initial `5` if statistical power warrants).
   - Test **cross-commit adaptive CI budget allocation** driven by calibrated `R(c)`.
3. **Prepare `M5` Failure Analysis & Explainability (`T-011`):**
   - Design 4-way failure classification (`Regression-associated`, `Flaky-test candidate`, `Environment-related`, `Inconclusive`), selective rerun logic, and SHAP/evidence formatting.

### Verification Requirements
- All major methodology changes (`T-009`, `T-010`, `T-011`) require user review/approval and `DECISION_LOG.md` updates where architectural choices change.
