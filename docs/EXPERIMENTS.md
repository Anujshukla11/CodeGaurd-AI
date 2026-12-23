# Experimental Protocol & Evaluation Plan

> **Status:** Protocol locked (`T-005`, 2026-12-18). Aligned with [RESEARCH_QUESTIONS.md](RESEARCH_QUESTIONS.md), [DATASETS.md](DATASETS.md), and Decision `D-003`. No experimental results exist yet; all runs will be recorded chronologically in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md) and synthesized in `EVALUATION_RESULTS.md`.

---

## 1. Core Integrity & Leakage-Prevention Rules

1. **No Cross-Dataset Conflation (`D-003`):** Real single-task experiments (`EXP-R*`, `EXP-Q*`, `EXP-P-REAL*`) must never be mixed with simulated reliability-injection experiments (`EXP-P-SIM*`, `EXP-F-SIM*`). Simulated joint runs must always carry the `[SIMULATED JOINT]` tag.
2. **Temporal Cutoff Integrity:** Any commit/change feature at commit $c_k$ may use *only* git history strictly preceding $c_k$'s commit timestamp (`t < timestamp(c_k)`). Post-commit fix sizes, future defect counts, or future test outcomes are forbidden.
3. **Defects4J Pre-Fix Test Separation:** Defects4J fixing commits frequently introduce *new* triggering tests. Experiments must explicitly track **pre-existing tests** vs. **patch-added triggering tests** so test-selection recall is never inflated by tests that did not exist before the bug fix.
4. **Project-Held-Out Grouping:** For snapshot datasets like FlakeFlagger (`test_features.csv`), train/validation/test splits **must** group by `project` (`GroupKFold` / Leave-One-Project-Out) so tests from the same project never appear in both training and evaluation folds.
5. **Calibration Isolation:** Post-hoc probability calibrators (Platt scaling, Isotonic regression) must be fitted strictly on held-out validation folds or prior time windows—never on the evaluation test fold.
6. **Honest Reporting:** Failed, null, and inconclusive runs must be logged in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md). Statistical significance requires paired tests (e.g., Wilcoxon signed-rank across bug/commit instances) with effect sizes and multiple-comparison awareness.

---

## 2. Experimental Tracks

### Track 1 — Change-Risk Prediction $R(c)$ (`EXP-R`)
- **Dataset:** Git commit histories of Defects4J Java projects: SZZ-labeled bug-inducing commits paired with sampled non-buggy commits (`szz_commits_v2.parquet`, `n=1,132`, `199` buggy = `17.58%` sampled rate vs. `0.90%–1.80%` natural window rates — PR-AUC must NOT be interpreted as expected production performance).
- **Confirmed Evaluation Roles (`2026-12-23`, Project Owner approved):**
  1. **Primary benchmark:** **Pooled chronological evaluation** on *all eligible non-empty commits* (`70/30` split, `max_train_ts < min_test_ts`).
  2. **Generalisation benchmark:** **Cross-project `GroupKFold`** (`5` folds, Leave-One-Project-Out) on *all eligible non-empty commits*, always reporting each held-out project's `n_test`, `n_pos`, prevalence, baseline PR-AUC, model PR-AUC, and macro mean.
  3. **Sensitivity analysis:** Repeat comparisons on the **`no_bulk` subset** — exact exclusion rule: drop commits where **`num_files_changed >= 20` OR `total_churn >= 1000`** (`80` commits dropped: `47` buggy, `33` clean; remaining `n=1,052`, `152` buggy). Bulk commits remain part of the primary workload.
  4. **Diagnostic analysis:** **Per-project chronological splits** with explicit `n_train`, `n_test`, `pos_te`, and low-power warnings (`pos_te < 5`).
- **Bootstrap Resampling Caveat:** Commit-level paired bootstrap (`1,000` resamples with replacement over commit indices) captures commit-sampling variance inside these `5` repositories only—NOT repository-level variability across arbitrary Java projects.
- **Candidate Models (Simple $\rightarrow$ Complex):**
  1. Churn-size heuristic baseline (lines added + deleted)
  2. Logistic Regression (L2, standardized features)
  3. Random Forest (depth-constrained)
  4. Gradient Boosted Trees (`LightGBM` / `XGBoost`), plus Platt/Isotonic calibration
- **Metrics:** PR-AUC (primary under class imbalance), Precision@K, Recall@K (top 5%, 10%, 20% commits), Brier score, Expected Calibration Error (ECE), reliability diagrams.

### Track 2 — Test-Reliability Prediction $Q(t)$ (`EXP-Q`)
- **Datasets:**
  - Primary: **FlakeFlagger** (`test_features.csv` + `test_results.csv`, 24 Java projects, ~3.6% flaky across 10,000 reruns).
  - External auxiliary check: **IDoFT** (`pr-data.csv`, `gr-data.csv`) for positive-case category breakdown (`OD`, `ID`, `TD`, `NOD`) only (never mixed into binary negative-control metrics).
- **Splits:** Strict **5-fold `GroupKFold` grouped by `project`** (plus Leave-One-Project-Out check on larger projects).
- **Targets:**
  - Binary flakiness probability $\hat{p}_{\text{flaky}}(t) = P(\text{IsFlaky}=1 \mid x_t)$, setting calibrated reliability $Q(t) = 1 - \hat{p}_{\text{flaky}}(t)$.
  - Sensitivity check against empirical pass rate `NumPassingRuns / 10000`.
- **Candidate Models:** Dummy/base-rate baseline $\rightarrow$ Logistic Regression $\rightarrow$ Random Forest $\rightarrow$ LightGBM (+ Platt & Isotonic calibration).
- **Metrics:** PR-AUC, Precision, Recall, F1 (at threshold tuned on inner validation folds), Brier score, ECE.

### Track 3 — Reliability-Aware Prioritisation $P(t, c)$ (`EXP-P`)
Evaluates hypotheses `H1`, `H2`, and `H3` under constrained CI execution budgets.

#### Track 3A: Real Regression Traces (`EXP-P-REAL`)
- **Data:** Defects4J active bugs (starting with a fast pilot batch—e.g., `Lang`, `Math`, `Time`, `Cli`, `Csv`—then expanding across the 17 projects) with extracted Git diffs, `tree-sitter-java` AST + dependency links, optional JaCoCo coverage, and real JUnit test execution durations $D(t)$ and pass/fail verdicts.

#### Track 3B: Controlled Semi-Synthetic Joint Simulation (`EXP-P-SIM`) `[SIMULATED JOINT]`
- Because Defects4J removes flaky tests, we inject controlled flakiness onto real Defects4J non-triggering test verdicts (and optional correlated environment-burst failures) using empirical flakiness rates sampled from FlakeFlagger (`NumFailingRuns / 10000`):
  - **Flakiness regimes tested:** `0%` (clean), `2%`, `5%`, `10%` flaky tests in suite (with realistic pass-to-fail flip probabilities calibrated to FlakeFlagger's empirical conditional failure rate among flaky tests), averaged across 5 fixed seeds.
- **Baselines & Ranking Methods Compared:**
  1. **Random ordering** (mean over fixed seeds)
  2. **Cost-only (shortest-first):** rank by $1 / D(t)$
  3. **History-only:** rank by historical failure rate (exposed to simulated flaky noise)
  4. **Static change-impact-only:** rank by `tree-sitter-java` + `NetworkX` relevance $I_{\text{static}}(t,c)$
  5. **Coverage-only & Additional-Coverage greedy:** Rothermel et al. (2001) baselines using JaCoCo coverage
  6. **Conceptual weighted heuristic:** $P(t, c) = \frac{R(c) \times I(t, c) \times Q(t)}{D(t)}$ and localized risk-weighted variant $\frac{R_{\text{local}}(t,c) \times I(t,c) \times Q(t)}{D(t)}$
  7. **Learned ranker:** `LightGBM` LambdaMART / pairwise ranker (if training features support cross-bug generalization without leakage)
- **Execution Budgets:** **10%**, **25%**, **50%** of total suite execution time $\sum_t D(t)$ (plus 100% full-suite ordering).
- **Metrics:**
  - **Fault detection under budget:** Fraction of bug-triggering faults detected within 10%, 25%, 50% time budget (primary budget metric).
  - **Time to First Fault (TTFF):** Cumulative test duration (ms/s) until first true regression test fails.
  - **NDCG@K** (`K = 5, 10, 20`) and **APFD / cost-cognizant APFDc** (reported strictly on 100% full-suite orderings where APFD assumptions hold).
  - **Wasted flaky-triage cost:** Number of flaky non-regression failures triggered within budget before hitting a true fault (or false alarms when no fault exists).

#### Required Ablation Studies (`EXP-P-ABL`)
Evaluate performance deltas when removing or substituting each signal:
- Without change risk $R(c)$ (tests `H1`)
- Without test reliability $Q(t)$ (tests `H2`)
- Without both $R(c)$ and $Q(t)$ (tests `H3`)
- Static AST relevance vs. dynamic JaCoCo coverage (`D-002` ablation)
- With vs. without dependency graph hop distance
- Cost-unaware ($D(t)=1$) vs. cost-aware ($D(t)$)

### Track 4 — Failure Analysis & Selective Rerun Policy (`EXP-F`) `[SIMULATED JOINT / REAL HYBRID]`
- Evaluates `H4` (whether calibrated confidence + selective reruns reduce misleading regression diagnoses).
- **Classes:** `Regression-associated`, `Flaky-test candidate`, `Environment-related`, `Inconclusive`.
- **Policy Comparison:**
  1. Naive (every failure = Regression)
  2. Blanket N=3 rerun on all failures
  3. Calibrated selective rerun (rerun only failures where calibrated reliability $Q(t)$, change relevance $I(t,c)$, and failure clustering yield intermediate confidence)
- **Metrics:** Macro-F1, per-class precision/recall, confusion matrix, ECE, **False-Regression Diagnosis Rate**, **Missed-Regression Rate**, and **Extra Rerun Budget Overhead (%)**.

---

## 3. Initial Pilot Scope (Fastest Validated Path)

To reach a verified end-to-end prototype around Weeks 6–7 without bottlenecking on all 854 Defects4J builds upfront:
1. Run `Track 2` (`EXP-Q`) immediately in Python using **FlakeFlagger's 9.91 MB summary CSVs** (no Colab required).
2. Run a **pilot Google Colab extraction** on 3 fast Maven Defects4J projects (target: `Lang`, `Math`, `Time` or `Cli`/`Csv` depending on build speed) to validate `EXP-R` and `EXP-P` end-to-end before scaling to remaining Defects4J projects.

---

## Related Documents

- [RESEARCH_QUESTIONS.md](RESEARCH_QUESTIONS.md)
- [DATASETS.md](DATASETS.md)
- [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md)
- [REPRODUCIBILITY.md](REPRODUCIBILITY.md)

