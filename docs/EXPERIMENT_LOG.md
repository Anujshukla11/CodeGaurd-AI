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

---

### EXP-R-002: Leakage-Safe Change-Risk Prediction (`R(c)`) on SZZ v2 Across 3 Evaluation Protocols (`T-017`)
- **Date:** 2026-12-21
- **Preservation Note (`D-008`):** `EXP-R-001` (`exp_r_001_results.json`) and `szz_commits.parquet` remain **completely unchanged** as historical preliminary baselines.
- **SZZ v1 vs. v2 Label Audit (`experiments/results/szz_v1_vs_v2_audit.json`):**
  - Upgrades: `is_meaningful_code_line` filter (skips blank, comments, Javadoc, imports/package, brace-only lines), skips pure-insertion anchor lines (`include_pure_insertions=False`), `git blame -w -M -C --porcelain`, `committer-time < fixed_ts` sanity guard, exact untruncated `git diff --numstat` + streaming hunk counts (`0` truncated diffs), empty commits dropped (`37` clean, `0` buggy).
  - **Label Deltas:** `v1 = 1,231` rows (`221` buggy) → `v2 = 1,132` non-empty rows (`199` buggy, `933` clean, `17.58%` sampled positive rate vs **`0.90%–1.80%` natural window base rates**). **`45` dropped, `23` added, `176` kept** (Jaccard: `Cli 0.654`, `Csv 0.700`, `Lang 0.720`, `Codec 0.720`, `Time 0.867`). `11/158` bugs yielded zero v2 blame targets (`Time` 6, `Codec` 2, `Lang` 2, `Cli` 1).
  - **Representative Examples:** Dropped true formatting noise (`Csv 1166ca605bcc`, `4,558` churn *"reformatted Java code"*; `Lang 22f9c428e33c` whitespace cleanup; `Codec 933331397104` Javadoc), gained move/rename links (`Csv 2ec4c994c045`, `Codec 4d67ff229be5`), **but** also dropped `Csv 086f434320e6` (real whitespace/escaping fix — false-negative trade-off!) and retained huge initial imports (`Time 0e07ac6b2cff`, `30,537` churn, `6` bugs; `Codec 1573a121c4fa`, `9,504` churn).
  - **Size Confound Persists:** Median churn is **`230` (buggy) vs `12` (clean) = `19.2x` ratio**; bulk commits (`>= 20` files or `>= 1,000` churn) are `47/199` (`23.6%`) buggy vs `33/933` (`3.5%`) clean.
- **Temporal Leakage Safeguards (`ISS-002`):** Full upstream repo history (`repo_prior_*`) buffered strictly at `committed_ts < query_ts`; `prior_buggy_file_commits` gated strictly on **`earliest_fixed_ts < query_ts`** (`342` non-zero rows; raises `ValueError` if timestamp column omitted).
- **Configuration & Artifacts:** `experiments/configurations/exp_r_002.yaml`, `scripts/build_szz_v2_and_audit.py`, `scripts/run_exp_r_002.py`, `experiments/results/exp_r_002_results.json`, `seed=42`, `n_bootstrap=1000`.
- **Actual Results — Variant 1 (`all_commits`, `n=1,132`, `buggy=199`, pooled test `n=340`, `29` positives = `8.53%`):**

| Feature Set | Model | Cal | Macro PP-PR | Pooled PR | CP-FoldPR | CP-Brier | 95% CI ΔPR vs Churn (CP) |
|---|---|---|---:|---:|---:|---:|---|
| `diff_only` | `churn_heuristic` | `none` | 0.2300 | 0.2989 | 0.5279 | 0.1657 | `[+0.000, +0.000]` |
| `diff_only` | `logistic_regression` | `sigmoid` | 0.2556 | 0.2979 | 0.5349 | 0.1134 | `[-0.047, +0.043]` |
| `diff_only` | `random_forest` | `sigmoid` | **0.3260** | 0.3115 | 0.6993 | 0.0897 | `[+0.079, +0.187]` |
| `diff_only` | `hist_gbdt` | `sigmoid` | 0.2424 | 0.3097 | 0.6568 | 0.0921 | `[+0.033, +0.144]` |
| `diff_plus_repo_commit_history` | `logistic_regression` | `sigmoid` | 0.2990 | 0.2600 | 0.5411 | 0.1093 | `[-0.025, +0.064]` |
| `diff_plus_repo_commit_history` | `random_forest` | `sigmoid` | 0.2890 | 0.3525 | **0.7276** | **0.0809** | `[+0.117, +0.227]` |
| `diff_plus_repo_commit_history` | `hist_gbdt` | `none` | 0.2872 | 0.3579 | 0.6804 | 0.0870 | `[+0.061, +0.186]` |
| `diff_plus_full_history_latency_safe` | `logistic_regression` | `sigmoid` | 0.2540 | 0.2580 | 0.5433 | 0.1105 | `[-0.031, +0.055]` |
| `diff_plus_full_history_latency_safe` | `random_forest` | `none` | 0.2470 | **0.3765** | 0.7116 | 0.0851 | `[+0.113, +0.214]` |
| `diff_plus_full_history_latency_safe` | `random_forest` | `sigmoid` | 0.2610 | 0.3705 | 0.7267 | 0.0825 | `[+0.112, +0.219]` |
| `diff_plus_full_history_latency_safe` | `hist_gbdt` | `sigmoid` | 0.2279 | 0.3505 | 0.7169 | 0.0846 | `[+0.085, +0.203]` |

- **Actual Results — Variant 2 (`no_bulk_commits`, `n=1,052`, `buggy=152`, pooled test `n=316`, `24` positives = `7.59%`):**

| Feature Set | Model | Cal | Macro PP-PR | Pooled PR (CI Δ vs Churn) | CP-FoldPR (CI Δ vs Churn) | CP-FoldROC |
|---|---|---|---:|---|---|---:|
| `diff_only` | `churn_heuristic` | `none` | 0.1965 | 0.1819 | 0.4270 | 0.8307 |
| `diff_only` | `random_forest` | `sigmoid` | 0.2518 | 0.3171 `[+0.042, +0.266]` | 0.5691 `[+0.030, +0.165]` | 0.9013 |
| `diff_plus_repo_commit_history` | `random_forest` | `sigmoid` | 0.2708 | 0.3882 `[+0.083, +0.377]` | 0.6499 `[+0.100, +0.238]` | 0.9135 |
| `diff_plus_full_history_latency_safe` | `random_forest` | `sigmoid` | **0.3001** | **0.4077** `[+0.077, +0.373]` | **0.6670** `[+0.106, +0.235]` | **0.9140** |
| `diff_plus_full_history_latency_safe` | `hist_gbdt` | `sigmoid` | 0.2605 | 0.3634 | 0.6459 | 0.9149 |

- **Per-Project Chronological Breakdown & Power Assessment (`all_commits`, `RF balanced+sigmoid`, `diff_plus_full_history_latency_safe`):**
  - `Cli` (`n_te=55`, `pos_te=2` — **LOW POWER**), `Codec` (`n_te=50`, `pos_te=1` — **LOW POWER**), `Csv` (`n_te=53`, `pos_te=3` — **LOW POWER**), `Time` (`n_te=52`, `pos_te=3` — **LOW POWER**), `Lang` (`n_te=132`, `pos_te=7`). **4 of 5 projects have `< 5` test positives**, so per-project PR-AUC estimates carry high variance.
- **Honest Comparison vs. `EXP-R-001` & Remaining Limitations:**
  1. Absolute `PR-AUC` values **dropped** once truncation/noise/leakage were fixed (`RF balanced+sigmoid` pooled `0.4668 → 0.3705`, cross-project `0.7579 → 0.7267` all / `0.6670` `no_bulk`; `churn_heuristic` `0.5878 → 0.5279` / `0.4270`). That is expected when cleaning inflated/truncated labels—not a claim of model superiority over `EXP-R-001`.
  2. Unlike `logistic_regression` (95% CI crosses 0 on every feature set), `random_forest` (`balanced+sigmoid`) shows a non-zero bootstrap CI gain over `churn_heuristic` cross-project (`[+0.112, +0.219]`) and on `no_bulk` (`[+0.106, +0.235]`), with `no_bulk` showing a consistent lift from full-repo commit history (`0.5691 → 0.6499`) and latency-safe known-bug history (`→ 0.6670`).
  3. Sampled positive rate (`17.6%`) remains ~`10x–19x` higher than natural project defect rates (`0.90%–1.80%`), so real-world precision will be substantially lower; Defects4J covers only a subset of real bugs (so "clean" commits include unrecorded defects).
- **Reproduction Commands:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/build_szz_v2_and_audit.py
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_r_002.py
  ```

#### `EXP-R-002` Confirmed Protocol Roles & Held-Out Fold Audit (`2026-12-23`, `exp_r_002_fold_audit.json`)
- **Confirmed Roles:** Primary = **pooled chronological (`all_commits`)**; Generalisation = **cross-project `GroupKFold` (`all_commits`)**; Sensitivity = **`no_bulk`** (exact rule: exclude `num_files_changed >= 20` **OR** `total_churn >= 1000`, dropping `80` commits: `47` buggy, `33` clean); Diagnostic = **per-project chronological** (low-power warning when `pos_te < 5`).
- **Resampling & Base-Rate Disclosure:** Bootstrap CIs (`n_boot=1000`, `seed=42`) are **paired commit-level resamples** over these `5` repositories and do **not** capture unobserved cross-repository variance. Sampled bug prevalence (`17.58%` all / `14.45%` `no_bulk`) far exceeds natural window rates (`0.90%–1.80%`); PR-AUC values are **not** expected production performance.
- **Held-Out Per-Project `GroupKFold` PR-AUC (`diff_plus_full_history_latency_safe`, `all_commits` `n=1,132`, `pos=199`, `17.58%`):**

| Held-Out Project | `n_test` | `n_pos` | Split Prev. | `churn_heuristic` | `LogReg (bal+sig)` | `RF (bal+sig)` | `HistGBDT (sig)` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `Cli` | 182 | 39 | 21.4% | 0.5610 | 0.5806 | 0.8156 | **0.8381** |
| `Codec` | 166 | 19 | 11.4% | 0.6449 | 0.5956 | **0.8335** | 0.7650 |
| `Csv` | 174 | 24 | 13.8% | 0.4710 | 0.4148 | **0.5968** | 0.5666 |
| `Lang` | 439 | 91 | 20.7% | 0.5881 | 0.6037 | **0.6862** | 0.6664 |
| `Time` | 171 | 26 | 15.2% | 0.3746 | 0.5218 | 0.7013 | **0.7485** |
| **Macro Mean** | — | — | — | **0.5279** | **0.5433** | **0.7267** | **0.7169** |

*(`no_bulk` sensitivity `n=1,052`, `pos=152`, `14.45%` — `RF (bal+sig)` vs `churn`: `Cli 0.7351 vs 0.4592` (`n=170, pos=31`), `Codec 0.7358 vs 0.5812` (`156, 14`), `Csv 0.5615 vs 0.3925` (`170, 22`), `Lang 0.6070 vs 0.4688` (`408, 70`), `Time 0.6958 vs 0.2333` (`148, 15`); macro mean `0.6670` vs `0.4270`.)*

---

### EXP-P-002 & EXP-P-SIM-002: Fair Apples-to-Apples Prioritisation, Adversarial Flakiness & Paired Stats (`T-018`)
- **Date:** 2026-12-23
- **Preservation Note (`D-008`):** `EXP-P-001` (`exp_p_001_results.json`) and `prioritization_candidates.parquet` remain **unchanged** as historical preliminary baselines.
- **Fixes Applied (`ISS-003`, `ISS-004`):**
  1. Rebuilt `prioritization_candidates_v2.parquet` (`10,567` rows, `141` pre-existing-trigger bugs) using `T-016` non-clique `repository_analyzer` v2: pre-existing trigger hit stayed **`97.0%`** (`5` missed) while non-trigger noise dropped **`62.4% → 55.2%`**.
  2. Neutral `risk_r = 1.0` inside single-PR ordering (removed future `minimized_patch` `R(c)` leakage).
  3. Accurate naming: `PointwiseTestRanker` (`LogisticRegression` / `HistGradientBoostingClassifier`), **NOT LambdaMART**.
  4. Strictly matched feature regimes: **Table A (`static_only`)** excludes `is_d4j_relevant` from ALL methods; **Table B (`static_plus_coverage`)** gives ALL methods equivalent coverage (`hybrid = max(I_v2, 0.85 * is_d4j_relevant)` for heuristics; `("relevance_i", "coverage_score", "log_duration")` for pointwise ML). Cost modes: `none` (`p`), `raw` (`p/d`), `dampened` (`p/(1+log1p(d))`).
  5. `[SIMULATED JOINT]` (`D-003`) removes non-overlap assumption via 6 scenarios: **`S0`** (`0%` fault-flaky, legacy upper bound), **`S1`** (`uniform_overlap` `2%/5%/10%`), **`S2`** (`adversarial_fault_flaky`, `25%` fault tests flaky at `5%/10%`), using observed FlakeFlagger non-zero fail rates, `Beta(19.3, 0.7)` prior matching `3.65%` prevalence over `20` past builds, and **both** `history_flaky_noise_only` and `history_mixed_signal` (`0.15` fault / `0.005` non-fault — **assumed simulation parameter, not observed Defects4J history**).
- **Configuration & Artifact:** `experiments/configurations/exp_p_002.yaml`, `scripts/build_candidates_v2.py`, `scripts/run_exp_p_002.py`, `experiments/results/exp_p_002_results.json`.
- **Resampling Caveat:** Paired Wilcoxon signed-rank tests (Holm-Bonferroni adjusted), rank-biserial `r`, and paired bootstrap 95% CIs (`n_boot=2000`, `seed=42`) resample **`bug_instance` (`n=141` across `5` repos)** and do **not** capture full cross-repository variance.

#### Track 3A — Table A: `static_only` (`141` Pre-Existing-Trigger Bugs, Zero Coverage, `R=1.0`)

| Method | `R@10%` | `R@25%` | `R@50%` | `APFD` | `APFDc` | `TTFF (s)` |
|---|---:|---:|---:|---:|---:|---:|
| `random` (5-seed avg) | 0.205 | 0.336 | 0.523 | 0.5080 | 0.5378 | 8.417 |
| `cost_only` (`1/D`) | 0.531 | 0.637 | 0.745 | 0.2390 | 0.7585 | 2.280 |
| `relevance_only` (`I_v2`) | 0.710 | 0.812 | 0.868 | 0.8557 | 0.8822 | 1.287 |
| `conceptual_heuristic` (`I_v2 / D`) | 0.650 | 0.764 | 0.863 | 0.6827 | 0.8527 | 1.464 |
| `dampened_joint` (`I_v2 / (1+log1p(D))`) | **0.724** | **0.826** | 0.875 | 0.8497 | **0.8909** | **1.207** |
| `pointwise_logreg_prob` (LOPO) | 0.455 | 0.557 | 0.737 | **0.9271** | 0.7433 | 7.394 |
| `pointwise_logreg_dampened` (LOPO) | 0.650 | 0.777 | 0.833 | 0.8838 | 0.8479 | 2.665 |
| `pointwise_hist_gbdt_prob` (LOPO) | 0.643 | 0.781 | 0.865 | 0.9122 | 0.8614 | 2.525 |
| `pointwise_hist_gbdt_raw` (LOPO) | 0.689 | 0.815 | 0.880 | 0.8321 | 0.8835 | 1.261 |
| `pointwise_hist_gbdt_dampened` (LOPO) | 0.685 | 0.806 | **0.904** | 0.9062 | 0.8886 | 1.555 |

- **Key Paired Stats (`static_only`, Holm-adjusted):**
  - `dampened_joint` **vs** `conceptual_heuristic`: `ΔR@10%=+0.0748` (`CI [+0.0284,+0.1259]`, `r=+0.758`, `p_holm=0.0119`); `ΔAPFDc=+0.0382` (`r=+0.782`, `p_holm=6.53e-13`); `ΔTTFF=-0.2570s` (`r=-0.800`, `p_holm=1.69e-13`).
  - `dampened_joint` **vs** `relevance_only`: **Not statistically significant** (`ΔR@10%=+0.0142`, `nz=2`, `p_holm=0.50`; `ΔAPFDc=+0.0086`, `p_holm=0.91`; `ΔTTFF=-0.0791s`, `p_holm=0.66`).
  - `pointwise_hist_gbdt_dampened` **vs** `dampened_joint`: **No significant gain** (`ΔR@10%=-0.0390`, `p_holm=0.125`; `ΔAPFDc=-0.0023`, `p_holm=0.912`). `pointwise_logreg_dampened` **loses** significantly (`ΔR@10%=-0.0745`, `p_holm=0.0059`).

#### Track 3A — Table B: `static_plus_coverage` (Matched `is_d4j_relevant` For ALL Methods)

| Method | `R@10%` | `R@25%` | `R@50%` | `APFD` | `APFDc` | `TTFF (s)` |
|---|---:|---:|---:|---:|---:|---:|
| `coverage_only` (`is_d4j_relevant`) | 0.673 | 0.775 | 0.856 | 0.8111 | 0.8736 | 1.395 |
| `hybrid_static_cov` | 0.666 | 0.775 | 0.856 | 0.8103 | 0.8727 | 1.399 |
| `hybrid_static_cov_dampened` | 0.666 | 0.775 | 0.856 | 0.8011 | 0.8725 | 1.405 |
| `pointwise_logreg_prob` (LOPO) | 0.646 | 0.752 | 0.865 | **0.9422** | 0.8598 | 2.709 |
| `pointwise_logreg_dampened` (LOPO) | 0.685 | 0.795 | 0.893 | 0.9305 | 0.8822 | 2.095 |
| `pointwise_hist_gbdt_prob` (LOPO) | 0.671 | 0.799 | 0.887 | 0.9245 | 0.8840 | 1.603 |
| `pointwise_hist_gbdt_raw` (LOPO) | **0.710** | **0.846** | **0.914** | 0.8792 | **0.9095** | **1.216** |
| `pointwise_hist_gbdt_dampened` (LOPO) | 0.693 | 0.813 | 0.912 | 0.9193 | 0.8996 | 1.370 |

- **Key Paired Stats (`static_plus_coverage`, Holm-adjusted):**
  - `pointwise_hist_gbdt_dampened` vs `hybrid_static_cov_dampened`: `R@10%` `Δ=+0.0266` (**n.s.**, `CI [-0.0326,+0.0865]`, `p_holm=1.0`); `APFDc` `Δ=+0.0271` (`r=+0.440`, `p_holm=4.21e-05`, though `CI [-0.0025,+0.0561]` touches 0); `TTFF` `r=-0.478`, `p_holm=3.24e-05`.
  - Per-project divergence: `Cli` (`n=29`) drops from `0.360` (`static_only`) to `0.155` (`hybrid_static_cov`) because coarse class-load coverage fires widely on `Cli`, whereas `Codec` (`n=18`) rises `0.678 → 0.772`.

#### Track 3B — `[SIMULATED JOINT]` Multi-Scenario Sensitivity (`EXP-P-SIM-002`, `5` Seeds, `10%` Suite Flakiness Shown; `2%`/`5%` in JSON)

| Scenario (Fault-Flaky Overlap) | `history_flaky_noise` `R@10%`/`Wasted` | `history_mixed_signal` `R@10%`/`Wasted` | `relevance_only` `R@10%`/`Wasted` | `conceptual_heuristic` `R@10%`/`Wasted` | `cost_unaware_joint` `R@10%`/`Wasted` | `dampened_joint` `R@10%`/`Wasted` | Flaky-Fault Subset `ΔR@10%` / `ΔTTFF` |
|---|---|---|---|---|---|---|---|
| **`S0_clean_ref` (`0.0%`, `0/830`)** | 0.504 / 0.652 | 0.766 / 0.603 | 0.710 / 0.061 | 0.650 / 0.142 | 0.713 / 0.011 | **0.727** / **0.017** | N/A |
| **`S1_uniform_10%` (`8.9%`, `74/830`)** | 0.504 / 0.652 | 0.766 / 0.589 | 0.710 / 0.054 | 0.652 / 0.140 | 0.712 / 0.011 | **0.726** / **0.013** | `+0.0137` / `-0.0181s` (`n=73`) |
| **`S2_adversarial_10%` (`25.8%`, `214/830`)** | 0.524 / 0.664 | 0.761 / 0.593 | 0.710 / 0.061 | 0.647 / 0.149 | 0.705 / 0.030 | **0.724** / **0.035** | `+0.0000` / `-0.0012s` (`n=203`) |

*(Note: `S2_adversarial_5%` `22.4%` overlap showed `WastedFlaky 0.034 → 0.018` and slight delay on flaky-fault subset `n=181`: `ΔR@10%=-0.0028`, `ΔTTFF=+0.0476s`; under `S2_10%`, `cost_unaware_joint` `APFDc` dipped `Δ=-0.0051`, `CI [-0.0093,-0.0015]` vs `relevance_only` — demonstrating Assumption 2 empirically! `WastedFlaky` reduction vs `relevance_only` at `10%` drops from `-72%` (`S0`) to **`-43%`** (`S2`, `p_holm=0.0029`).)*

- **Reproduction Commands:**
  ```powershell
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/build_candidates_v2.py
  & "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -u scripts/run_exp_p_002.py
  ```

---

### EXP-P-003: Two-Stage Provenance-Aware Selection, Diversity & Tiered Coverage Fusion (`T-021`)
- **Date:** 2026-12-23
- **Preservation Note (`D-008`):** `EXP-P-001`, `EXP-P-002`, and `EXP-P-SIM-002` remain untouched.
- **Dataset & Sample Sizes:** `prioritization_candidates_v3.parquet` (`10,567` pairs, `141` pre-existing-trigger bugs: `Lang=60`, non-`Lang=81` [`Cli=29, Time=19, Codec=18, Csv=15`]; multi-method `>1`: **`39`** [`Cli=10, Codec=5, Csv=2, Lang=14, Time=8`]; multi-class `>1`: `13` [`Cli=5, Codec=4, Csv=1, Lang=0, Time=3` — exploratory / low power]). Extracted strictly from pre-fix `bug_sha` with receiver mapping (`v2.1`: trigger `static>0` `97.0%`, non-trigger `55.2% → 53.8%`) and `< buggy_ts` separate `co_change` (`34.9%` triggers vs `2.2%` non-triggers). Zero silent discards (fallback tier preserves every test).
  - **Multi-method `44 → 39` clarification:** The earlier pre-run estimate (`44` bugs: `Cli=13, Codec=5, Csv=3, Lang=14, Time=9`) counted all `158` extracted bugs without filtering `is_pre_existing_trigger == 1`. Both `prioritization_candidates_v2.parquet` and `prioritization_candidates_v3.parquet` contain the exact same **`39`** eligible multi-method bugs once the `5` patch-added-only trigger bugs are excluded: `Cli-1` (`5` methods), `Cli-15` (`2`), `Cli-21` (`9`), `Csv-2` (`2`), and `Time-6` (`3`). Zero bugs changed `num_changed_methods` between v2 and v3.
- **Stage-1 Hop Sweep (`1..4`, `166` pre-existing triggers / `10,401` non-triggers):**
  - `h=1 syntax_only`: Rec `0.765` (`rescued=39`), Noise `0.109`, Prec `0.112`, Size `16.2%` (`21.4%` cost).
  - `h=1 +inferred`: Rec `0.837` (`27`), Noise `0.171`, Prec `0.081`, Size `23.1%` (`27.1%` cost).
  - `h=2 syntax_only`: Rec **`0.934`** (`11`), Noise **`0.234`**, Prec `0.067`, Size `30.2%` (`37.2%` cost).
  - `h=2 +inferred`: Rec `0.970` (`5`), Noise `0.353`, Prec `0.047`, Size `42.5%` (`50.0%` cost); `+cochange`: Rec `0.976` (`4`, `+1`), Noise `0.356`.
  - `h=3 +inferred`: Rec `0.988` (`2`), Noise `0.440`, Size `50.7%` (`59.5%` cost).
  - `h=4 +inferred`: Rec `0.988` (`2`), Noise `0.488`, Size `54.3%` (`62.4%` cost).
- **Headline Ranking Comparison (`R@10%`, `APFDc`, `CompCov@10%`, `Cli`, `Macro5`, `non-Lang`, `MM39`, `MC13`):**
  - `flat_random`: P=`0.192`, M5=`0.180`, Lang=`0.260`, nonL=`0.142`, APFDc=`0.5169`, CC10=`0.449`, Cli=`0.062`.
  - `flat_relevance_v21_random_tie`: P=`0.679`, M5=`0.625`, Lang=`0.865`, nonL=`0.541`, APFDc=`0.8645`, CC10=`0.642`, Cli=`0.391`, MM=`0.642`, MC=`0.327`.
  - `flat_relevance_v21_dur_tie`: P=`0.707`, M5=`0.656`, Lang=`0.908`, nonL=`0.557`, APFDc=`0.8773`, CC10=`0.676`, Cli=`0.343`, MM=`0.683`, MC=`0.358`.
  - `flat_dampened_v21_dur_tie`: P=**`0.721`**, M5=**`0.673`**, Lang=**`0.925`**, nonL=**`0.570`**, APFDc=**`0.8860`**, CC10=`0.723`, Cli=`0.343`, MM=`0.683`, MC=`0.358`.
  - `two_stage_h2_ordinary_random_tie`: P=`0.665`, M5=`0.596`, Lang=`0.900`, nonL=`0.490`, APFDc=`0.8547`, CC10=`0.654`, Cli=`0.234`, MM=`0.588`, MC=`0.278`.
  - `two_stage_h2_ordinary_dur_tie`: P=`0.698`, M5=`0.655`, Lang=`0.917`, nonL=`0.536`, APFDc=`0.8727`, CC10=`0.724`, Cli=`0.197`, MM=`0.651`, MC=`0.454`.
  - `two_stage_h2_diverse_tier_dur_tie`: P=`0.705`, M5=`0.665`, Lang=`0.917`, nonL=`0.549`, APFDc=`0.8708`, CC10=`0.738`, Cli=`0.205`, MM=`0.678`, MC=`0.381`.
  - `two_stage_h2_diverse_pool_dur_tie`: P=`0.670`, M5=`0.622`, Lang=`0.900`, nonL=`0.499`, APFDc=`0.8526`, CC10=**`0.788`**, Cli=`0.172`, MM=`0.626`, MC=`0.338`.
  - `two_stage_h2_plus_cochange_dur_tie`: P=`0.698`, M5=`0.655`, APFDc=`0.8732`, CC10=`0.724`, Cli=`0.197`.
  - `flat_cov_only_dur_tie`: P=`0.673`, M5=`0.626`, APFDc=`0.8736`, Cli=`0.155`.
  - `deprecated_max_fusion_ref_dur_tie` *(read-only ref)*: P=`0.666`, M5=`0.615`, APFDc=`0.8727`, Cli=`0.155`.
  - `tiered_cov_after_mirror_h2_dur_tie`: P=`0.698`, M5=`0.655`, APFDc=`0.8743`, CC10=`0.724`, Cli=`0.197`.
- **Key Paired Holm Stats (`n=141` bug resamples; does not capture 5-repo variance):**
  - `two_stage_h2_ordinary_dur` vs `flat_relevance_v21_dur`: `R@10%` `Δ=-0.0089` (`p_holm=1.0`, n.s.); `APFDc` `Δ=-0.0046` (`p_holm=1.0`, n.s.); **`CompCov@10%` `Δ=+0.0484` (`CI [+0.0178,+0.0823]`, `r=+0.556`, `p_holm=0.0102`)**.
  - `diverse_pool_dur` vs `ordinary_dur`: `APFDc` **`Δ=-0.0200`** (`p_holm=2.02e-5`); `CompCov@10%` **`Δ=+0.0637`** (`p_holm=8.54e-4`). (`diverse_pool_rand`: `APFDc Δ=-0.0191`, `p_holm=7.50e-8`; `CompCov@10% Δ=+0.0930`, `p_holm=9.00e-7`.)
  - `diverse_tier_dur` vs `ordinary_dur`: all n.s. (`R@10% +0.0074`, `p_holm=1.0`; `CompCov@10% +0.0136`, `p_holm=0.29`).
  - `tiered_cov_after_mirror_h2_dur` vs `deprecated_max_fusion_ref_dur`: `R@10%` `Δ=+0.0319` (`p_holm=0.955`, n.s.); `APFDc` `r=+0.512`, `p_holm=6.03e-5` (**directional consistency, NOT a uniformly large practical effect!**).
    - **Paired `APFDc` effect-size distribution (`n=141`):** `improved=78`, `worsened=22`, `tied=41`, **`mean=+0.0016`**, **`median=+0.0005`** (`nonzero median=+0.0034`), `std=0.1660`, `min=-0.9183` (`Csv-5`), `p10=-0.0027`, `p25=0.0000`, `p75=+0.0083`, `p90=+0.0552`, `max=+0.6299` (`Time-17`). `54/100` nonzero bugs shifted by `<0.01`, while `17` gained `>+0.05` (top 3: `Time-17 +0.6299`, `Time-19 +0.5309`, `Time-9 +0.5178`) and `10` regressed `<-0.05` (`Csv-5 -0.9183`, `Cli-3 -0.7944`, `Cli-27 -0.5647`). *(Vs `flat_cov_only_dur`: `improved=89, worsened=22, tied=30`, `mean=+0.0007`, `median=+0.0005`, `std=0.1661`, `64/111` nonzero `<0.01`.)*
    - **Practical meaning:** Tiered coverage prevents broad coarse-coverage overrides in the typical case (many small wins, eliminating the `Cli` `0.155` collapse marginally to `0.197`), yet average `APFDc` magnitude is near zero and heavy-tailed negative cases remain (`Csv-5`, `Cli-3/-27`) where static dependencies missed the true trigger.
  - **Root cause of `Cli` drop (`0.343 → 0.197`):** `Cli` has `237` non-triggers at `dist_syntax_only=1` (vs `75` at `static_relevance_v21 >= 0.80`) and only `1` `direct_method_syntax_hit` (`16` inferred method calls).
- **Artifact:** `experiments/configurations/exp_p_003.yaml`, `scripts/run_exp_p_003.py`, `experiments/results/exp_p_003_results.json`.

---

### EXP-R-003: Strictly Pre-Commit Architecture-Metric Ablation for `R(c)` (`T-021`, `RQ5`)
- **Date:** 2026-12-23
- **Preservation Note (`D-008`):** `EXP-R-001` and `EXP-R-002` remain untouched.
- **Dataset & Leakage Check:** `szz_commits_v2.parquet` (`1,132` non-empty commits, `199` buggy = `17.58%` sampled vs `~0.9%–1.8%` natural rates) + `szz_v2_arch_features.parquet` mined strictly from **`commit.parents[0]`** (`parent_ts_le_commit=1132/1132`, `658` commits matched pre-commit prod classes; `474` `NaN` handled via fold median + missingness indicator). Latency-safe `prior_buggy_file_commits` gated on `earliest_fixed_ts < committed_ts`.
- **Correlational Spearman Diagnostics (NOT Causal):** `total_churn +0.4623`, `arch_matched_prod_classes +0.3091` (`rho(churn)=+0.3312`), `arch_max_complexity +0.1751`, `arch_mean_complexity +0.1657`, `arch_max_pagerank +0.1531`, `arch_max_instability +0.1118`, `arch_max_betweenness +0.0996`, `arch_max_ca -0.0036 (p=0.93)`, `arch_max_ce +0.0401 (p=0.30)`.
- **Ablation Summary (`all_commits` `n=1,132`, `no_bulk` `n=1,052`; `RF balanced+sigmoid` shown; full `LogReg`/`HistGBDT`/fold tables in JSON):**

| Feature Set | All `PoolPR` (`ΔF0` CI) | All `CP-FoldPR` (`Cli/Cod/Csv/Lan/Tim`) | All `PP-PR` | `no_bulk` `PoolPR` (`ΔF0` CI) | `no_bulk` `CP-FoldPR` |
|---|---|---|---|---|---|
| `B0_churn_only` (`churn_heuristic`) | 0.2989 (`--`) | 0.5279 (`0.561/0.645/0.471/0.588/0.375`) | 0.230 | 0.1819 (`--`) | 0.4270 |
| `F0_diff_only` | 0.3115 (`--`) | 0.6993 (`0.806/0.756/0.599/0.679/0.657`) | 0.326 | 0.3171 (`--`) | 0.5691 |
| `F1_diff_plus_repo_history` | 0.3525 (`+0.041 [-0.02,+0.13]`) | **0.7276** (`0.811/0.801/0.625/0.684/0.717`) | 0.289 | 0.3882 (`+0.071 [-0.02,+0.18]`) | 0.6499 |
| `F2_diff_plus_full_history` | 0.3705 (`+0.059 [-0.01,+0.15]`) | 0.7267 (`0.816/0.834/0.597/0.686/0.701`) | 0.261 | 0.4077 (`+0.091 [-0.03,+0.18]`) | **0.6670** |
| `A0_arch_only` | 0.2389 (`-0.073 [-0.22,+0.12]`) | 0.3907 (`0.633/0.304/0.252/0.371/0.395`) | 0.216 | 0.3372 (`+0.020 [-0.21,+0.23]`) | 0.3935 |
| `A1_diff_plus_coupling` | 0.3320 (`+0.020 [-0.03,+0.08]`) | 0.6527 (`0.794/0.678/0.591/0.648/0.553`) | 0.365 | 0.3673 (`+0.050 [-0.02,+0.11]`) | 0.5282 |
| `A2_diff_plus_cent_cc_coh` | 0.3784 (**`+0.067 [+0.01,+0.13]`**) | 0.7271 (`0.833/0.835/0.583/0.694/0.690`) | 0.344 | 0.4207 (**`+0.104 [+0.00,+0.20]`**) | 0.6434 |
| `A3_diff_plus_all_arch` | 0.3794 (`+0.068 [-0.00,+0.15]`) | 0.7132 (`0.829/0.804/0.557/0.682/0.693`) | **0.403** | 0.4173 (`+0.100 [-0.01,+0.23]`) | 0.6102 |
| `A4_full_history_plus_all_arch` | **0.4233** (**`+0.112 [+0.03,+0.23]`**) | 0.7141 (`0.828/0.814/0.568/0.682/0.679`) | 0.362 | **0.4471** (`+0.130 [-0.01,+0.24]`) | 0.6537 |

- **Direct `A4 - F2` Paired Bootstrap Delta 95% CIs (ALL cross 0 — strictly inconclusive beyond `F2`):**
  - `all_commits` `RF`: Pooled `+0.0528 [-0.025, +0.133]`; Cross-proj pooled `-0.0224 [-0.065, +0.022]`.
  - `all_commits` `HistGBDT`: Pooled `+0.0571 [-0.017, +0.154]`; Cross-proj pooled `+0.0018 [-0.036, +0.039]`.
  - `no_bulk` `RF`: Pooled `+0.0394 [-0.071, +0.146]`; Cross-proj pooled `-0.0415 [-0.087, +0.018]`.
  - `no_bulk` `HistGBDT`: Pooled `+0.0108 [-0.104, +0.118]`; Cross-proj pooled `-0.0292 [-0.074, +0.020]`.
- **Modeling Decision & Caveat:** **`EXP-R-003` does NOT establish reliable cross-project predictive improvement from architecture features.** Architecture metrics (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`, `call_cohesion_proxy`) are kept **OUT of the primary `R(c)` formula** for now. SZZ sampled prevalence (`17.58%` vs `~0.9%–1.8%` natural rates) and residual `19.2x` median churn confound (`ISS-001`) remain prominent caveats.
- **Artifact:** `experiments/configurations/exp_r_003.yaml`, `scripts/run_exp_r_003.py`, `experiments/results/exp_r_003_results.json`.

---

### EXP-Q-002: Nested Unseen-Project Calibration & `[SIMULATED SEQUENTIAL]` Beta-Binomial `Q(t)` (`T-019`)
- **Date:** 2026-12-23
- **Preservation Note (`D-008`):** `EXP-Q-001` (`exp_q_001_results.json`) remains untouched.
- **Dataset & Config:** `experiments/configurations/exp_q_002.yaml`, `FlakeFlagger` (`22,236` tests matched 1:1 with `test_results.csv`, `24` projects, `811` flaky = `3.65%`, project skew `0.00%` `jimfs` to `62.03%` `alluxio`). Strict 5-fold `GroupKFold` (`n_splits=5`, `seed=42`, `n_bootstrap=2000`, resampling unit = **`project`, `n=24`**).
- **Track A Complete Reconciled Tables (Empirically Measured — `exp_q_002_results.json`; discrimination separated from calibration):**

| Feature Set | Model | `cw` | Cal. | FoldPR | FoldROC | FoldLL | FoldBrier | FoldECE | FoldAECE | `ProjBSS` |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| `full` (`23`) | `dummy_prior` | — | `none` | 0.0405 | 0.5000 | 0.1773 | 0.0394 | 0.0326 | 0.0477 | `+0.0000` |
| `full` (`23`) | `logistic_regression` | `None` | `none` | 0.0709 | 0.5272 | 0.4462 | 0.1035 | 0.1186 | 0.1170 | `-1.8544` |
| `full` (`23`) | `logistic_regression` | `balanced` | `none` | 0.0891 | 0.4980 | 1.1688 | 0.2895 | 0.4242 | 0.4269 | `-28.6372` |
| `full` (`23`) | `logistic_regression` | `balanced` | `sigmoid` | 0.1030 | 0.6246 | 0.1781 | 0.0396 | 0.0320 | 0.0412 | `-0.0005` |
| `full` (`23`) | `logistic_regression` | `balanced` | `isotonic` | 0.0750 | 0.5798 | 0.1789 | 0.0405 | 0.0421 | 0.0491 | `-0.0445` |
| `full` (`23`) | `logistic_regression` | `balanced` | `temperature` | 0.0885 | 0.4979 | 0.7440 | 0.2704 | 0.4753 | 0.4751 | `-27.2690` |
| `full` (`23`) | `random_forest` | `None` | `none` | 0.1313 | 0.6728 | 0.1808 | 0.0462 | 0.0605 | 0.0606 | `-0.4383` |
| `full` (`23`) | `random_forest` | `balanced` | `none` | 0.1338 | 0.6732 | 0.2458 | 0.0670 | 0.1193 | 0.1222 | `-2.4338` |
| `full` (`23`) | `random_forest` | `balanced` | `sigmoid` | 0.1359 | 0.6693 | **0.1646** | **0.0383** | 0.0356 | **0.0378** | **`+0.0434`** |
| `full` (`23`) | `random_forest` | `balanced` | `isotonic` | **0.1430** | 0.6692 | 0.1685 | 0.0387 | 0.0369 | 0.0414 | `+0.0109` |
| `full` (`23`) | `random_forest` | `balanced` | `temperature` | 0.1338 | 0.6732 | 0.2230 | 0.0597 | 0.0912 | 0.0906 | `-1.5288` |
| `full` (`23`) | `hist_gbdt` | `None` | `none` | 0.1119 | 0.6380 | 0.2137 | 0.0526 | 0.0597 | 0.0586 | `-0.3842` |
| `full` (`23`) | `hist_gbdt` | `balanced` | `none` | 0.0983 | 0.5773 | 0.3769 | 0.1189 | 0.1842 | 0.1864 | `-5.9912` |
| `full` (`23`) | `hist_gbdt` | `None` | `sigmoid` | 0.1013 | 0.6048 | 0.1694 | 0.0389 | 0.0348 | 0.0383 | `+0.0069` |
| `full` (`23`) | `hist_gbdt` | `None` | `isotonic` | 0.0689 | 0.5588 | 0.1780 | 0.0392 | 0.0329 | 0.0386 | `-0.0042` |
| `full` (`23`) | `hist_gbdt` | `None` | `temperature` | 0.1119 | 0.6380 | 0.2028 | 0.0541 | 0.0767 | 0.0761 | `-0.7067` |
| `static_plus_churn` (`19`) | `logistic_regression` | `balanced` | `none` | 0.0718 | 0.5445 | 0.8937 | 0.2615 | 0.4133 | 0.4122 | `-33.1134` |
| `static_plus_churn` (`19`) | `logistic_regression` | `balanced` | `sigmoid` | 0.0450 | 0.5054 | 0.1803 | 0.0397 | 0.0322 | 0.0422 | `+0.0189` |
| `static_plus_churn` (`19`) | `logistic_regression` | `balanced` | `isotonic` | 0.0532 | 0.5305 | 0.1815 | 0.0402 | 0.0350 | 0.0469 | `-0.0487` |
| `static_plus_churn` (`19`) | `logistic_regression` | `balanced` | `temperature` | 0.0716 | 0.5444 | 0.6973 | 0.2486 | 0.4532 | 0.4532 | `-27.5745` |
| `static_plus_churn` (`19`) | `random_forest` | `None` | `none` | **0.1352** | **0.7554** | 0.1787 | 0.0396 | 0.0466 | 0.0435 | `-0.4302` |
| `static_plus_churn` (`19`) | `random_forest` | `balanced` | `none` | 0.0836 | 0.7009 | 0.3030 | 0.0828 | 0.1648 | 0.1675 | `-6.1643` |
| `static_plus_churn` (`19`) | `random_forest` | `balanced` | `sigmoid` | 0.0474 | 0.6237 | 0.1771 | 0.0394 | 0.0316 | 0.0379 | `+0.0180` |
| `static_plus_churn` (`19`) | `random_forest` | `balanced` | `isotonic` | 0.0486 | 0.6207 | 0.1819 | 0.0394 | 0.0314 | 0.0419 | `+0.0144` |
| `static_plus_churn` (`19`) | `random_forest` | `balanced` | `temperature` | 0.0836 | 0.7009 | 0.2602 | 0.0702 | 0.1084 | 0.1129 | `-4.5024` |
| `static_plus_churn` (`19`) | `hist_gbdt` | `None` | `none` | 0.0790 | 0.6533 | 0.2107 | 0.0429 | 0.0450 | 0.0471 | `-0.3905` |
| `static_plus_churn` (`19`) | `hist_gbdt` | `None` | `sigmoid` | 0.0598 | 0.6334 | 0.1768 | 0.0394 | 0.0297 | 0.0400 | `+0.0096` |
| `static_plus_churn` (`19`) | `hist_gbdt` | `None` | `isotonic` | 0.1221 | 0.6420 | 0.1733 | 0.0390 | 0.0322 | 0.0418 | `-0.0356` |
| `static_plus_churn` (`19`) | `hist_gbdt` | `None` | `temperature` | 0.0790 | 0.6533 | 0.1941 | 0.0442 | 0.0507 | 0.0546 | `-0.6883` |

*(Full `static` 11-feature rows + all `static_plus_churn` `cw=None`/`balanced` rows stored in `exp_q_002_results.json`. Significant paired project-level Holm results at `p_holm < 0.05` (`n=24`): `Brier` — `spc:LR:sig` `0.00075`, `spc:LR:iso` `0.00066`, `spc:HGB:iso` `0.01039`, `full:LR:sig` `0.00136`, `full:LR:iso` `0.00122`; `LogLoss` — `spc:LR:sig` `0.00417`, `spc:LR:iso` `0.00407`, `full:LR:sig` `0.00407`, `full:LR:iso` `0.00269`; `AECE` — `spc:LR:sig` `0.00029`, `spc:LR:iso` `0.00034`, `spc:RF:sig` `0.00965`, `spc:RF:iso` `0.01016`, `spc:RF:temp` `0.00335`, `full:LR:sig` `0.00048`, `full:LR:iso` `0.00048`. **Zero** `PR-AUC` calibration comparisons reached significance.)*
- **Track B (`[SIMULATED SEQUENTIAL]`, `full` cold-start `RF bal+sigmoid` vs global train base rate vs `Beta(1,1)`, `5` seeds):**
  - `kappa=5, n=10`: `global` `Brier=0.00114, MAE=0.0161, FlakyCov=0.902`; `ML prior` `Brier=0.00115, MAE=0.0148, FlakyCov=0.895`.
  - `kappa=20, n=10`: `global` `Brier=0.00419, MAE=0.0317, FlakyCov=0.651`; `ML prior` `Brier=0.00425, MAE=0.0293, FlakyCov=0.448`; `n=50`: `FlakyFalseConf=0.409` (ML) vs `0.575` (global).
  - `kappa=50, n=10`: `global` `Brier=0.00650, FlakyCov=0.352`; `ML prior` `Brier=0.00660, FlakyCov=0.141` *(overconfident prior!)*.
  - *Statistical coverage audit:* Track B set `p_true = p_emp` from `test_results.csv` (`25,790 / 26,765` rows have `NumFailingRuns == 0`, giving exact `q_true = 1.0` in simulation, plus `147` rows with `NumFailingRuns > 0` and `IsFlaky == 0`). Zero observed failures in finite runs does **not** prove latent real-world reliability `= 1.0`. Open-support equal-tailed `(0, 1)` Beta intervals mechanically exclude point mass `q_true = 1.0` (`ci_coverage_all=0.01–0.03`); we do **not** treat swapping to `[q_lo, 1.0]` as a coverage correction. Future controlled simulations (`T-023`) must test coverage against known **interior** latent reliabilities `q_latent ∈ (0, 1)`.
- **Artifact:** `scripts/run_exp_q_002.py`, `experiments/results/exp_q_002_results.json`.
