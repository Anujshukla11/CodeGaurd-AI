# ML Methodology — CodeGuard AI

> **Last Updated:** 2026-12-23 (`T-019`).  
> **Scope & Epistemic Rule:** This document records the verified mathematical definitions, feature sets, split protocols, leakage guards, probability calibration strategies, statistical testing procedures, and known limitations across all CodeGuard AI ML components. **No model output is treated as fact**, and **no experiment is cited as supporting improvement unless its evaluation supports it**. Simulated joint/sequential runs are explicitly marked `[SIMULATED JOINT]` or `[SIMULATED SEQUENTIAL]`.

---

## 1. Component Overview & Data Separation

CodeGuard AI keeps its four ML/ranking tracks strictly separated by dataset schema and prediction target (`D-003`, `D-008`):

| Component | Target | Source Dataset | Real vs. Simulated | Key Module(s) |
|---|---|---|---|---|
| **Change Risk `R(c)`** | `P(commit c introduces ≥1 Defects4J bug)` | `szz_commits_v2.parquet` (`1,132` non-empty commits across 5 Apache/Joda repos; `199` buggy = `17.58%` sampled) | Real Git commits; SZZ-inferred noisy labels (`ISS-001`) | `ml/change_risk/{features,pipeline}.py` |
| **Test Reliability `Q(t)`** | `1 - P(test t is flaky)` + credible interval | FlakeFlagger (`processed_data.csv` `22,236` tests, `24` projects, `811` flaky = `3.65%` + `test_results.csv` `10,000+`-run empirical pass/fail counts) | Track A: Real unseen-project snapshots. Track B: `[SIMULATED SEQUENTIAL]` Bernoulli streams from real empirical rates | `ml/test_reliability/{pipeline,sequential}.py` |
| **Test Prioritisation `P(t,c)`** | Execution order under `10%`, `25%`, `50%` duration budgets | `prioritization_candidates_v2/v3.parquet` (`10,567` pairs, `141` pre-existing-trigger bugs, real Ant JUnit durations) | Track 3A: Real Defects4J regression suites (`bug_sha` AST). Track 3B (`EXP-P-SIM-002`): `[SIMULATED JOINT]` flakiness injection | `ml/test_ranking/{ranker,two_stage}.py` |
| **Failure Analysis & XAI (`T-023`)** | 4-way cautious triage (`regression`, `flaky_candidate`, `environment`, `inconclusive`) & selective reruns | Planned (`T-023`, held until `T-019` calibration review completes) | Not implemented yet | Planned: `ml/failure_analysis/`, `ml/explainability/` |

> **Never conflate evidence across capabilities (`T-021`):** Evidence for architecture-aware impact analysis (`syntax_h2` recall/noise), component coverage (`CompCov@10%`), commit defect prediction (`R(c)`), and test-reliability calibration (`Q(t)`) answer distinct questions and must be evaluated and reported independently.

---

## 2. Change-Risk Prediction `R(c)` (`EXP-R-002`, `EXP-R-003`)

### 2.1 Primary Features vs. Excluded Architecture Features
- **Primary feature sets (`EXP-R-002`):**
  - `diff_only` (`11` untruncated `--numstat` + streaming hunk features): `lines_added`, `lines_deleted`, `total_churn`, `num_files_changed`, `num_java_files_changed`, `num_prod_java_files_changed`, `num_test_files_changed`, `num_hunks`, `max_file_churn`, `change_entropy` (Shannon diffusion entropy over file churn), `add_delete_ratio`.
  - `diff_plus_repo_commit_history` (`14`): adds full-repo strictly past (`committed_ts < query_ts`) `repo_prior_max_file_commits`, `repo_prior_mean_file_commits`, `repo_prior_author_commits`.
  - `diff_plus_full_history_latency_safe` (`15`): adds `prior_buggy_file_commits` gated strictly on **`earliest_fixed_ts < query_ts`**.
- **Excluded from primary `R(c)` formula (`EXP-R-003`):** Pre-commit (`commit.parents[0]`) architecture metrics (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`, `call_cohesion_proxy`, complexity, test-link gap) did **not** demonstrate statistically reliable incremental cross-project improvement beyond `F2` (`A4 - F2` 95% CIs all cross 0; unnormalized `Ca/Ce` degraded `RF` cross-project PR-AUC `0.6993 → 0.6527`).

### 2.2 Evaluation Protocols & Leakage Guards
- **Four-tier role split (confirmed):**
  1. Primary: pooled chronological (`70/30`, timestamp tie-advanced so `max(train_ts) < min(test_ts)` asserted programmatically).
  2. Generalisation: 5-fold cross-project `GroupKFold` (`all_commits`), reporting every held-out repository alongside macro mean.
  3. Sensitivity: `no_bulk` (`num_files_changed >= 20` **OR** `total_churn >= 1000` excluded; `80` commits dropped).
  4. Diagnostic: per-project chronological (`low_power` flagged when `n_test_positives < 5`; `4/5` projects are low power).
- **Verification-latency guard (`ISS-002`):** `build_commit_feature_table` raises `ValueError` if `include_buggy_history=True` without an explicit `label_available_ts_col`. Bug labels enter history counts strictly after `earliest_fixed_ts < query_ts`.
- **Prominent SZZ caveats (`ISS-001`):** Sampled positive prevalence (`17.58%` all / `14.45%` `no_bulk`) far exceeds natural project window rates (`~0.90%–1.80%`), and residual **`19.2x` median churn confounding** (`230` vs `12` lines) persists. PR-AUC numbers must **not** be presented as expected production precision.

---

## 3. Test Reliability `Q(t)` — Cold-Start + Sequential Beta-Binomial (`T-019`, `EXP-Q-002`)

### 3.1 Feature Sets (Snapshot Pre-Execution vs. Full)
1. **`static` (`11` features):** 8 test smells + `testLength`, `numAsserts`, `num_third_party_libs` (purely AST/static, zero execution required).
2. **`static_plus_churn` (`19` features):** `static` + 8 historical code-churn modification windows (`window5`..`window10000`) — usable **pre-execution** in CI.
3. **`full` (`23` features):** adds dynamic `ExecutionTime`, `numCoveredLines`, `projectSourceLinesCovered`, `projectSourceClassesCovered`.

Missing values (`273` rows for `testLength`, `numAsserts`, `numCoveredLines`) are imputed inside each training fold using `SimpleImputer(strategy="median", add_indicator=True)`. `test_results.csv` empirical counts (`NumFailingRuns`, `NumPassingRuns`) are **strictly excluded** from all feature matrices.

### 3.2 Calibration Methods & Nested Validation (Zero Leakage)
Every outer fold holds out entire unseen projects via 5-fold `GroupKFold` (`assert train_groups.isdisjoint(test_groups)`). All calibrators and threshold tuners are fitted **exclusively inside inner 3-fold `GroupKFold` splits of training projects**:

1. **`none`:** raw classifier probability `p_raw`.
2. **`sigmoid` (Platt scaling):** `CalibratedClassifierCV(method="sigmoid", cv=inner_splits)` — fits a 2-parameter logistic mapping on out-of-fold scores.
3. **`isotonic`:** `CalibratedClassifierCV(method="isotonic", cv=inner_splits)` — non-parametric monotonic step function (flexible, higher variance under extreme cross-project shift).
4. **`temperature`:** 1-parameter logit scaling `sigmoid(logit(p) / T)` with `T > 0` chosen by bounded minimization of inner-OOF binary log-loss. Strictly rank-preserving (`PR-AUC` / `ROC-AUC` unchanged) and lowest variance under prevalence skew.

### 3.3 Why Uniform ECE Alone Is Insufficient Under `3.65%` Prevalence
Because FlakeFlagger contains `96.35%` non-flaky tests and project base rates span **`0.00%` (`jimfs`) to `62.03%` (`alluxio`)**, most predicted probabilities cluster in `[0.0, 0.1]`. Fixed-width 10-bin **Uniform ECE** mixes nearly all predictions into bin 0 and hides systematic over-/under-confidence inside low-probability tails. `ml/common/metrics.py` therefore tracks **four complementary proper/calibration diagnostics** per fold and per project:
- **`Brier Score`** (mean squared probability error) & **`Brier Skill Score` (`1 - Brier / Brier_train_prior`)** using leak-free training-fold prevalence as reference.
- **`Log Loss`** (strictly proper scoring rule sensitive to confident wrong predictions, computed with `labels=[0,1]` for single-class projects like `jimfs`).
- **`Uniform ECE`** (`10` equal-width bins in `[0, 1]`).
- **`Adaptive Quantile ECE`** (`10` equal-count sorted bins resolving skewed tails).

Pooled OOF `ROC-AUC` across heterogeneous `GroupKFold` folds can distort baselines (`Dummy ROC-AUC` dropped to `0.26` in `EXP-Q-001` despite exact `0.50` per fold), so **per-fold** and **per-project macro** averages are primary, and paired calibration tests resample **`project` (`n=24`)** — **not** individual tests (`22,236`), avoiding pseudoreplication.

### 3.4 Sequential Beta-Binomial Updater (`ml/test_reliability/sequential.py`)
To handle cold-start vs. established CI tests honestly without giving brand-new tests false confidence:
- **Prior:** `alpha_0 = kappa * (1 - p_0)`, `beta_0 = kappa * p_0`, where `p_0 = P_cold(flaky | x_t)` is clipped to `[1e-4, 1 - 1e-4]` and `kappa > 0` sets effective prior strength (tested at `5, 20, 50`).
- **Posterior after `s` stable and `f` flaky observations (with optional exponential decay `decay ∈ (0, 1]`):**
  - `E[Q(t)] = alpha / (alpha + beta)`
  - Exact two-sided Beta credible interval `[q_lo, q_hi]` (default `90%`).
  - `uncertainty_width = q_hi - q_lo` (explicitly wide when `n_obs == 0`, shrinking monotonically as CI evidence accumulates).
  - `evidence_tier`: `cold_start` (`0`), `low_history` (`1–9`), `moderate_history` (`10–49`), `established` (`>= 50`).
- **Regression-safe rerun updating (`update_rerun_pair`):**
  - `Pass → Pass`: stable evidence (`alpha += 1`).
  - `Pass ↔ Fail` on identical code: flaky flip evidence (`beta += 1`).
  - `Fail → Fail`: counted separately as `n_deterministic_fail_events` so genuine deterministic regressions **never** degrade `Q(t)`.
- **Online runtime variance:** Welford's algorithm tracks `(runtime_mean, runtime_std, runtime_cv)`, returning `None` for `std`/`cv` until `>= 2` executions exist. (Note: FlakeFlagger lacks per-run duration series, so variance features are ready for future live CI / `RTPTorrent` streams but inactive on FlakeFlagger.)

### 3.5 `EXP-Q-002` Verified Summary (`experiments/results/exp_q_002_results.json`)
- **Track A (Real FlakeFlagger, `22,236` tests, `24` projects, strict 5-fold `GroupKFold`):**
  - Best calibrated overall model: `full` `random_forest` (`balanced` + `sigmoid`) → `FoldPR=0.1359` (`3.36x` dummy `0.0405`), `FoldLL=0.1646` (vs `0.1773` dummy), `FoldBrier=0.0383` (vs `0.0394`), `FoldECE=0.0356`, `FoldAECE=0.0378` (vs `0.0477` dummy), `ProjBSS=+0.0434` (positive skill over training prior!).
  - **Paired project-level significance (`n=24` projects, Holm-adjusted):**
    - `full` `LogReg balanced`: `sigmoid` / `isotonic` strongly beat uncalibrated `none` (`Brier Δ=-0.2116`, `p_holm=0.0014`; `Adaptive ECE Δ=-0.3268`, `p_holm=0.0005`), recovering from severe balanced-weight distortion (`ProjBSS=-28.64`).
    - `static_plus_churn` `HistGBDT` (`isotonic` vs `none`): `Brier r=-0.747`, `p_holm=0.0104`.
    - **`full` `RF balanced` (`sigmoid` vs `none`):** lowered fold Brier (`0.0670 → 0.0383`) and AECE (`0.1222 → 0.0378`), **but project-level Holm tests across `n=24` repos did NOT reach significance** (`Brier p_holm=1.0`; `Adaptive ECE Δ=-0.0382`, `CI [-0.0839, +0.0040]`, `p_holm=0.451`).
  - **Negative calibration findings (retained honestly):**
    - 1-parameter `temperature` scaling failed on `class_weight="balanced"` (no intercept to undo balanced prior shift: `LogReg FoldLL=0.7440`, `RF FoldLL=0.2230`) and slightly degraded `HistGBDT cw=None` (`FoldBrier 0.0526 → 0.0541`).
    - On `static_plus_churn`, `CalibratedClassifierCV(sigmoid)` hurt `RF balanced` `FoldPR` (`0.0836 → 0.0474`); `HistGBDT cw=None + isotonic` performed better (`FoldPR=0.1221`, `FoldLL=0.1733`).
- **Track B (`[SIMULATED SEQUENTIAL]`, empirical rates from `test_results.csv`, `5` seeds):**
  - **Prior strength matters sharply:** `kappa=5` outperformed `kappa=20` and `kappa=50` on flaky tests (`n=10`: `Brier=0.00115` vs `0.00425`/`0.00660`; `FlakyCov=0.895` vs `0.448`/`0.141` nominal `90%`). High `kappa` (`20–50`) produces overconfident priors under cross-project shift.
  - **ML prior vs. global base-rate prior (honest verdict):** `cold_start_ml_prior` did **NOT** beat `global_train_base_rate` on `Brier` error (`kappa=5, n=10`: `0.00115` vs `0.00114`; `kappa=20, n=0`: `0.00948` vs `0.00935`), though it reduced `MAE` slightly (`0.0440` vs `0.0475` at `n=0`; `0.0148` vs `0.0161` at `n=10`, `kappa=5`) and reduced `flaky_false_confident` at `kappa=20, n=50` (`0.409` vs `0.575`).
  - **Boundary-coverage caveat:** Two-sided equal-tailed Beta intervals `[q_lo, q_hi]` gave `ci_coverage_all = 0.01–0.03` because `96.35%` of tests sit exactly on `q_true = 1.0` outside open `(0, 1)` support. Downstream triage (`T-023`) should use **one-sided lower confidence bounds** `[q_lo, 1.0]` for boundary checks alongside flaky-only coverage diagnostics.

---

## 4. Test Prioritisation `P(t, c)` (`EXP-P-002`, `EXP-P-SIM-002`, `EXP-P-003`)

- **Flat baseline preserved:** `flat_relevance_v21` and `flat_dampened_v21` (`I_v21 / (1 + log1p(D))`) remain mandatory reference benchmarks (`R@10% = 0.707–0.721`, `Macro5 = 0.656–0.673`). Raw `1/D` division is rejected due to sub-10ms over-amplification.
- **Pointwise ML disclosure:** `PointwiseTestRanker` (`ml/test_ranking/ranker.py`) is a pointwise binary classifier (`LogisticRegression` / `HistGradientBoostingClassifier`), **not** a pairwise/listwise LambdaMART ranker.
- **Two-stage & diversity findings (`ml/test_ranking/two_stage.py`, `EXP-P-003`):**
  - `syntax_only` two-hop impact pruning gives `93.4%` trigger recall at `23.4%` non-trigger noise (`30.2%` suite); adding inferred edges raises recall to `97.0%` at `35.3%` noise.
  - Fallback tiers ensure zero silent test discards.
  - Historical co-change (`< buggy_ts`) stays strictly separated and did not materially improve early-budget `R@10%` (`nz=0/141`).
  - `diverse_stage1_pool` increases `CompCov@10%` (`+0.064`, `p_holm=8.5e-4`) at the cost of `APFDc` (`-0.020`, `p_holm=2.0e-5`) on predominantly single-trigger bugs (`125/141`).
  - Tiered coverage fusion eliminates coarse `max(I_static, 0.85 * is_d4j_relevant)` overrides directionally (`APFDc`: `78` wins / `22` losses / `41` ties, `p_holm=6.0e-5`), but median per-bug effect is small (`+0.0005`, mean `+0.0016`, `std=0.1660`, heavy tails).
- **Mandatory reporting rules (`D-010`):** Always report 5-project macro, `Lang` vs. non-`Lang`, random-tie vs. duration-tie sensitivity, equal candidate sets/budgets, paired Wilcoxon + rank-biserial `r` + paired bootstrap 95% CIs + Holm-Bonferroni correction, and resampling-unit caveats (`5` repos do not span unobserved repository diversity).

---

## 5. Planned Failure Analysis & Explainability (`T-023` — Held Until `T-019` Review)

Will evaluate **non-punitive** flaky-candidate flagging and calibrated selective rerun policies (using `Q(t)` mean + credible interval + evidence tier from Section 3.4) against punitive `I × Q` down-weighting under `S1`/`S2` overlapping flakiness, reporting `Missed/Delayed Regressions`, `WastedFlaky`, `Rerun Overhead`, `Macro-F1`, and calibration error.

---

## 6. Reproducibility & Artifact Preservation

- Every experiment uses a versioned YAML config under `experiments/configurations/` with fixed seeds and writes a separate JSON artifact under `experiments/results/` without overwriting prior runs (`D-008`).
- Key commands:
  - `scripts/run_exp_q_001.py`, `scripts/run_exp_q_002.py`
  - `scripts/run_exp_r_002.py`, `scripts/run_exp_r_003.py`
  - `scripts/run_exp_p_002.py`, `scripts/run_exp_p_003.py`

