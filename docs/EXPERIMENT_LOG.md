# Experiment Log

> Failed, inconclusive, and baseline runs are recorded here honestly without cherry-picking.

---

### EXP-Q-001: FlakeFlagger Test-Reliability Baseline (`Q(t)`) Under Strict Project-Held-Out `GroupKFold`
- **Date:** 2026-12-20
- **Hypothesis / RQ:** Baseline evaluation for `RQ1` / `RQ2` (`test_reliability` $Q(t)$): how well do static test smells/metrics vs. full static + dynamic + churn features predict test flakiness on **unseen projects**, and how does post-hoc probability calibration affect Brier score and ECE?
- **Dataset & Version:** `AlshammariA/FlakeFlagger` `processed_data.csv` (`22,236` rows, `24` Java projects, `811` flaky tests = `3.65%` positive rate), aligned 1:1 with Zenodo `4450723/test_results.csv`.
- **Split Strategy:** Strict 5-fold `GroupKFold` grouped by `project` (zero project overlap between train and test folds asserted programmatically). Inner 3-fold `GroupKFold` used exclusively on training folds for Platt/Isotonic calibration and F1 threshold tuning.
- **Feature Sets:**
  - `full`: `23` features (8 test smells, `testLength`, `numAsserts`, `num_third_party_libs`, `numCoveredLines`, `ExecutionTime`, `projectSourceLinesCovered`, `projectSourceClassesCovered`, 8 historical churn windows).
  - `static`: `11` pre-execution static features (test smells, `testLength`, `numAsserts`, `num_third_party_libs`).
- **Configuration & Artifact:** `experiments/configurations/exp_q_001.yaml`, `experiments/results/exp_q_001_results.json`.
- **Actual Results (5-Fold `GroupKFold` Mean Across Folds & Pooled OOF):**

| Feature Set | Model | Class Weight | Calibration | Fold Mean PR-AUC | Fold Mean ROC-AUC | Fold Mean Brier | Fold Mean ECE | Pooled F1@OOF |
|---|---|---|---|---:|---:|---:|---:|---:|
| `full` | `dummy_prior` | `None` | `none` | 0.0405 | 0.5000 | 0.0394 | 0.0326 | 0.0000 |
| `full` | `logistic_regression` | `None` | `none` | 0.0709 | 0.5272 | 0.1035 | 0.1186 | 0.1047 |
| `full` | `logistic_regression` | `balanced` | `sigmoid` | 0.1030 | 0.6246 | 0.0396 | **0.0320** | 0.0664 |
| `full` | `random_forest` | `None` | `none` | 0.1313 | **0.6728** | 0.0462 | 0.0605 | **0.1484** |
| `full` | `random_forest` | `balanced` | `sigmoid` | 0.1359 | 0.6693 | **0.0383** | 0.0356 | 0.0753 |
| `full` | `random_forest` | `balanced` | `isotonic` | **0.1430** | 0.6692 | 0.0387 | 0.0369 | 0.0895 |
| `full` | `hist_gbdt` | `None` | `none` | 0.1119 | 0.6380 | 0.0526 | 0.0597 | 0.1067 |
| `full` | `hist_gbdt` | `None` | `sigmoid` | 0.1013 | 0.6048 | 0.0389 | 0.0348 | 0.0486 |
| `full` | `hist_gbdt` | `None` | `isotonic` | 0.0689 | 0.5588 | 0.0392 | 0.0329 | 0.0460 |
| `static` | `logistic_regression` | `None` | `none` | 0.0704 | 0.6056 | 0.0421 | 0.0377 | **0.1288** |
| `static` | `logistic_regression` | `balanced` | `sigmoid` | **0.0942** | 0.6399 | **0.0390** | **0.0316** | 0.0417 |
| `static` | `random_forest` | `None` | `none` | 0.0681 | 0.5461 | 0.0413 | 0.0403 | 0.1095 |
| `static` | `random_forest` | `balanced` | `sigmoid` | 0.0653 | **0.6644** | 0.0393 | 0.0323 | 0.0704 |
| `static` | `hist_gbdt` | `None` | `none` | 0.0712 | 0.4997 | 0.0429 | 0.0450 | 0.0671 |

- **Interpretation & Key Findings:**
  1. **Cross-project generalisation is substantially harder than within-project CV:** Best unseen-project `FoldMean PR-AUC` reaches `0.1430` (`3.53x` above dummy baseline `0.0405`), confirming that predicting flakiness on completely unseen repositories remains noisy and requires probabilistic caution rather than hard binary blocking.
  2. **Calibration reduces overconfidence & Brier error:** Platt (`sigmoid`) and Isotonic calibration cut `LogisticRegression` Brier (`0.1035 -> 0.0396`) and `RandomForest` Brier (`0.0462 -> 0.0383`) and ECE (`0.0605 -> 0.0356`) cleanly.
  3. **Full vs. Static feature ablation:** Adding `ExecutionTime`, coverage footprint, and historical churn lifts best `FoldMean PR-AUC` from `0.0942` (`static`) to `0.1430` (`full`). Interestingly, on `static`-only features, regularized `LogisticRegression` outperforms uncalibrated tree models (`PR-AUC 0.0942` vs `0.0681`/`0.0712`).
  4. **Important methodological artifact observed:** Because FlakeFlagger projects vary wildly in flaky prevalence (e.g., `alluxio` `62%` vs. `assertj-core` `0.016%`), **pooling OOF predictions across `GroupKFold` folds** artificially depressed `Dummy ROC-AUC` to `0.2623` (vs. exact `0.5000` per-fold mean) and degraded cross-fold `F1@OOF` for calibrated models. Future `EXP-Q` iterations should evaluate **per-fold / per-project ranking metrics** and tune thresholds per prevalence regime or compare `LightGBM` + vocabulary features.
- **Limitations:** Snapshot-only features (no longitudinal per-commit history); `273` rows have `NaN` on AST/coverage metrics (imputed via fold median + indicator).
- **Reproduction Command:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_q_001.py
  ```

---

### EXP-R-001: Change-Risk Prediction (`R(c)`) on SZZ-Labeled Defects4J Commits *(PRELIMINARY — See `ISS-001`, `ISS-002`)*
> **Audit Banner (`2026-12-21`, `D-008`):** Retained verbatim as a **historical preliminary baseline**. Do not treat as reliable research evidence until `EXP-R-002` fixes the `12.9x` B-SZZ diff-size confound, `50k` char truncation (`45/221` buggy diffs), `40` empty clean diffs (`ISS-001`), and `prior_buggy_file_commits` verification-latency leakage (`ISS-002`).
- **Date:** 2026-12-20
- **Hypothesis / RQ:** Baseline evaluation for Change-Risk prediction `R(c)`: how accurately do commit diff metrics (`diff_only`) and diff + past-only sampled commit history (`diff_plus_history`) predict whether a commit induces a real Defects4J bug under strict chronological (`70%/30%`) and 5-fold cross-project (`GroupKFold`) evaluation?
- **Dataset & Version:** `szz_commits.parquet` built from Colab-extracted Defects4J `v3.0.1` traces (`minimized_patch` mapped back via pre-fix `git blame --porcelain` SZZ on upstream bare Git clones of `Cli`, `Codec`, `Csv`, `Lang`, `Time`), sampling clean commits uniformly across each project's Defects4J timeline:
  - Total: `1,231` commits (`221` defect-inducing = `17.95%`, `1,010` clean): `Cli` (`235`/`47`), `Codec` (`174`/`24`), `Csv` (`177`/`27`), `Lang` (`465`/`93`), `Time` (`180`/`30`).
- **Split Strategy:**
  1. Global chronological split (`train=861` earlier commits, `test=370` later commits; `max_train_ts < min_test_ts`, `test` positive rate = `10.27%`).
  2. Strict 5-fold `GroupKFold` across the `5` projects (each held-out fold is an entire unseen repository).
- **Feature Sets (`ml/change_risk/features.py`):**
  - `diff_only` (`11` features): `lines_added`, `lines_deleted`, `total_churn`, `num_files_changed`, `num_java_files_changed`, `num_prod_java_files_changed`, `num_test_files_changed`, `num_hunks`, `max_file_churn`, `change_entropy`, `add_delete_ratio`.
  - `diff_plus_history` (`15` features): `diff_only` + 4 past-only (`t < committed_ts`) file/author counters (`prior_max_file_commits`, `prior_mean_file_commits`, `prior_buggy_file_commits`, `prior_author_commits`).
- **Configuration & Artifact:** `experiments/configurations/exp_r_001.yaml`, `experiments/results/exp_r_001_results.json`.
- **Actual Results:**

| Feature Set | Model | Class Weight | Calibration | Chrono PR-AUC | Chrono ROC-AUC | Chrono R@20% | Chrono Brier | Chrono ECE | Cross-Proj FoldPR | Cross-Proj FoldROC | Cross-Proj FoldBrier |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `diff_plus_history` | `churn_heuristic` | `None` | `none` | 0.3616 | 0.8422 | 0.605 | 0.0877 | 0.0724 | 0.5878 | 0.8765 | 0.1210 |
| `diff_plus_history` | `logistic_regression` | `None` | `none` | 0.3110 | 0.7406 | 0.500 | 0.0905 | 0.0502 | 0.6603 | 0.8827 | 0.0925 |
| `diff_plus_history` | `logistic_regression` | `balanced` | `sigmoid` | 0.3128 | 0.7366 | 0.474 | 0.0895 | 0.0351 | 0.6595 | 0.8889 | 0.0937 |
| `diff_plus_history` | `random_forest` | `None` | `none` | 0.4256 | 0.8767 | 0.711 | 0.0745 | 0.0484 | 0.7399 | 0.9276 | 0.0769 |
| `diff_plus_history` | `random_forest` | `balanced` | `sigmoid` | 0.4668 | 0.8978 | **0.763** | 0.0742 | 0.0517 | **0.7579** | **0.9337** | **0.0741** |
| `diff_plus_history` | `hist_gbdt` | `None` | `none` | 0.3944 | 0.8641 | 0.658 | 0.0869 | 0.0603 | 0.7216 | 0.9302 | 0.0812 |
| `diff_plus_history` | `hist_gbdt` | `None` | `sigmoid` | 0.3548 | 0.8482 | 0.632 | 0.0800 | 0.0338 | 0.7434 | 0.9325 | 0.0762 |
| `diff_only` | `churn_heuristic` | `None` | `none` | 0.3616 | 0.8422 | 0.605 | 0.0877 | 0.0724 | 0.5878 | 0.8765 | 0.1210 |
| `diff_only` | `logistic_regression` | `None` | `none` | 0.3702 | 0.8594 | 0.632 | 0.0827 | 0.0710 | 0.6664 | 0.8983 | 0.0958 |
| `diff_only` | `logistic_regression` | `balanced` | `sigmoid` | 0.3748 | 0.8625 | 0.632 | 0.0847 | 0.0584 | 0.6693 | 0.8966 | 0.0962 |
| `diff_only` | `random_forest` | `None` | `none` | 0.4549 | 0.9012 | **0.763** | **0.0711** | 0.0392 | 0.7031 | 0.9241 | 0.0823 |
| `diff_only` | `random_forest` | `balanced` | `sigmoid` | 0.4427 | **0.9081** | **0.763** | **0.0711** | 0.0412 | 0.7152 | 0.9273 | 0.0823 |
| `diff_only` | `hist_gbdt` | `None` | `none` | **0.4720** | 0.9074 | 0.737 | 0.0730 | 0.0374 | 0.6764 | 0.9276 | 0.0843 |
| `diff_only` | `hist_gbdt` | `None` | `sigmoid` | 0.4399 | 0.9013 | **0.763** | 0.0731 | **0.0320** | 0.6953 | 0.9294 | 0.0821 |

- **Interpretation & Limitations:**
  1. Tree ensembles (`hist_gbdt`, `random_forest`) substantially outperform `churn_heuristic` and `logistic_regression` on both temporal holdout and cross-project generalization (`ROC-AUC 0.90–0.93`).
  2. Past-only history features derived only from the subsampled `1,231`-commit trace table slightly lowered `hist_gbdt` chronological `PR-AUC` (`0.4720 -> 0.3944`) while boosting cross-project `random_forest` (`0.7152 -> 0.7579`). Next iteration (`T-009`) should query full Git commit history per file rather than sampled commit subsets, and evaluate per-project chronological splits individually alongside global chronological pooling.
- **Reproduction Command:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_r_001.py
  ```

---

### EXP-P-001: Real (`EXP-P-REAL`) & `[SIMULATED JOINT]` (`EXP-P-SIM`) Test Prioritisation & Ablations *(PRELIMINARY — See `ISS-003`, `ISS-004`)*
> **Audit Banner (`2026-12-21`, `D-008`):** Retained verbatim as a **historical preliminary baseline**. Do not treat heuristic-vs-learned deltas as apples-to-apples or simulated `WastedFlaky` cuts as realistic bounds until `EXP-P-002` and `EXP-P-SIM-002` fix mixed static/coverage inputs (`ISS-003`), non-overlapping flaky/fault simulation (`ISS-004`), and add paired statistical tests + CIs.
- **Date:** 2026-12-20
- **Hypotheses / RQs:** Investigates `H1` (`R(c)` contribution), `H2` (`Q(t)` contribution), `H3` (joint prioritisation under `10%`, `25%`, `50%` time budgets), and compares `(R*I*Q)/D` vs. cost-dampened scoring `dampened_joint` (`(R*I*Q)/(1+log1p(D))`) and Leave-One-Project-Out `HistGBDT` learned ranking.
- **Dataset & Version:** `prioritization_candidates.parquet` (`10,567` `(project, bug_id, test_class)` pairs across `158` Defects4J bugs in `Cli`, `Codec`, `Csv`, `Lang`, `Time` with real Ant JUnit class timings `D(t)` and strictly pre-fix `bug_sha` AST/graph relevance `I(t, c)`). Primary evaluation uses the **`141` bugs with pre-existing trigger classes** (`Cli` 29, `Codec` 18, `Csv` 15, `Lang` 60, `Time` 19); `158`-bug results (including `17` bugs with patch-added triggers) are logged separately for completeness.
- **Configuration & Artifact:** `experiments/configurations/exp_p_001.yaml`, `experiments/results/exp_p_001_results.json`.
- **Track 3A Results (`EXP-P-REAL`, `141` Pre-Existing Trigger Bugs, Zero Simulation):**

| Strategy | R@10% | R@25% | R@50% | APFD | APFDc | NDCG@10 | TTFF (s) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `random` | 0.205 | 0.336 | 0.523 | 0.5080 | 0.5378 | 0.1470 | 8.417 |
| `cost_only` (`1/D`) | 0.531 | 0.637 | 0.745 | 0.2390 | 0.7585 | 0.0378 | 2.280 |
| `coverage_only` (`is_d4j_relevant`) | 0.673 | 0.775 | 0.856 | 0.8111 | 0.8736 | 0.4645 | 1.395 |
| `relevance_only` (`I(t,c)`) | 0.710 | 0.812 | 0.868 | 0.8508 | 0.8810 | 0.6873 | 1.296 |
| `risk_relevance_cost` (`Q=1`) | 0.643 | 0.750 | 0.856 | 0.6334 | 0.8424 | 0.2195 | 1.586 |
| `reliability_relevance_cost` | 0.643 | 0.750 | 0.856 | 0.6334 | 0.8424 | 0.2195 | 1.586 |
| `cost_unaware_joint` | 0.710 | 0.812 | 0.868 | 0.8508 | 0.8810 | 0.6873 | 1.296 |
| `conceptual_heuristic` (`(R*I*Q)/D`) | 0.643 | 0.750 | 0.856 | 0.6334 | 0.8424 | 0.2195 | 1.586 |
| `dampened_joint` (`/(1+log1p(D))`) | **0.724** | 0.826 | 0.875 | 0.8420 | 0.8896 | 0.6600 | **1.221** |
| `learned_hist_gbdt_prob` (LOPO) | 0.661 | 0.778 | 0.900 | **0.9244** | 0.8804 | **0.7697** | 1.443 |
| `learned_hist_gbdt_cost_norm` (LOPO) | 0.712 | **0.832** | **0.922** | 0.8813 | **0.9119** | 0.7266 | 1.260 |

*(All-158-bug reference check: `learned_hist_gbdt_cost_norm` `R@10%=0.696, R@25%=0.808, R@50%=0.906, APFDc=0.8983`; `dampened_joint` `R@10%=0.675, R@25%=0.765, R@50%=0.815, APFDc=0.8438`; `relevance_only` `R@10%=0.662, APFDc=0.8358`; `conceptual_heuristic` `R@10%=0.592, APFDc=0.7983`.)*

- **Track 3B Results (`[SIMULATED JOINT]` `EXP-P-SIM`, `141` Bugs x `5` Seeds `{42..46}`):**
  - Strictly past-only flaky failure rates `Q_hat(t) = (20 - past_fails + 19) / 40` from 20 prior simulated builds drawn from FlakeFlagger's empirical flaky failure distribution (zero target leakage).

| Strategy | 2% Flakiness `R@10%` | 2% `APFDc` | 2% `WastedFlaky` | 5% Flakiness `R@10%` | 5% `APFDc` | 5% `WastedFlaky` | 10% Flakiness `R@10%` | 10% `APFDc` | 10% `WastedFlaky` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `random` | 0.205 | 0.5378 | 0.057 | 0.205 | 0.5378 | 0.163 | 0.205 | 0.5378 | 0.315 |
| `history_only` (`prior_fail_rate`) | 0.521 | 0.7543 | 0.132 | 0.504 | 0.7483 | 0.357 | 0.497 | 0.7367 | 0.660 |
| `relevance_only` | 0.710 | 0.8810 | 0.010 | 0.710 | 0.8810 | 0.043 | 0.710 | 0.8810 | 0.062 |
| `risk_relevance_cost` (no `Q`) | 0.643 | 0.8424 | 0.043 | 0.643 | 0.8424 | 0.128 | 0.643 | 0.8424 | 0.221 |
| `reliability_relevance_cost` (no `R`) | 0.643 | 0.8424 | 0.035 | 0.643 | 0.8427 | 0.102 | 0.643 | 0.8433 | 0.182 |
| `conceptual_heuristic` | 0.643 | 0.8424 | 0.035 | 0.643 | 0.8427 | 0.102 | 0.643 | 0.8433 | 0.182 |
| `cost_unaware_joint` (`R*I*Q`) | 0.710 | 0.8811 | 0.004 | 0.710 | 0.8818 | **0.016** | 0.713 | 0.8827 | **0.011** |
| `dampened_joint` | **0.724** | 0.8897 | 0.004 | **0.724** | 0.8902 | 0.024 | **0.727** | 0.8911 | 0.023 |
| `learned_hist_gbdt_q_gated` | 0.689 | **0.8948** | **0.001** | 0.689 | **0.8947** | 0.018 | 0.690 | **0.8950** | 0.023 |

- **Interpretation & Methodological Findings:**
  1. **Raw `1/D` over-amplifies millisecond tests:** `conceptual_heuristic` suffered a `-0.2174 APFD` drop vs `relevance_only` (`0.6334` vs `0.8508`) because sub-10ms tests got scaled `100x+`. Replacing raw `1/D` with `(1 + log1p(D))` (`dampened_joint`) eliminated that penalty and achieved the highest `R@10%` across both real (`0.724`) and simulated (`0.727`) evaluations.
  2. **Within-commit `R(c)` invariance:** Within one commit `c`, commit-level scalar `R(c)` leaves test ordering unchanged (`reliability_relevance_cost` == `conceptual_heuristic`). Future `T-010` experiments should test **file/component-level risk** and **adaptive cross-PR budget allocation**.
  3. **Reliability gating protects early CI runs:** Under `10%` flakiness, `Q_hat(t)` reduced `WastedFlaky` by **63%–82%** compared with `relevance_only` and by **97%** compared with naive `history_only` (`0.660 -> 0.023`).
- **Reproduction Command:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_p_001.py
  ```
