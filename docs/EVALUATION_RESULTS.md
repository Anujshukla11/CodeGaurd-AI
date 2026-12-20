# Evaluation Results Summary (Historical Preliminary M1–M2 Baselines)

> [!WARNING]
> **Audit Caveat (`2026-12-21`, Decision `D-008`):** While **`EXP-Q-001`** verified cleanly against `exp_q_001_results.json`, the **`EXP-R-001`** and **`EXP-P-001`** results below are **HISTORICAL PRELIMINARY BASELINES ONLY** and must **NOT** be cited as final research findings until `ISS-001`–`ISS-004` ([ISSUES.md](ISSUES.md)) are remediated in `EXP-R-002`, `EXP-P-002`, and `EXP-P-SIM-002`:
> - `ISS-001`: `szz_commits.parquet` has a `12.9x` median diff-size confound (`12,262` vs `950` chars), `45/221` buggy diffs truncated at `50k` chars, and `40` empty clean diffs.
> - `ISS-002`: `prior_buggy_file_commits` leaks future defect discovery (ignores verification latency `t_fix`).
> - `ISS-003`: `EXP-P-001` gave `learned_hist_gbdt` dynamic classloader proxy `is_d4j_relevant` while heuristics saw `static_relevance` only (where `imports_pkg` cliques fired on `62.4%` of non-triggers), and scored `R(c)` on `minimized_patch`.
> - `ISS-004`: `EXP-P-SIM` never marks true fault tests flaky (clean-separation upper bound only).
>
> All original numbers are preserved intact below per `D-008` for historical transparency.

> **Last Verified:** 2026-12-20 (Audit banner added `2026-12-21`)  
> **Rule:** Every metric in this document comes from executed experiments logged in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md). All joint flakiness-injection experiments are explicitly marked **`[SIMULATED JOINT]`** per [Decision D-003](DECISION_LOG.md).

---

## 1. Executive Research Summary

Across three initial benchmark tracks (`EXP-Q-001`, `EXP-R-001`, and `EXP-P-001`), CodeGuard AI tested the building blocks of **Calibrated Reliability-Aware Regression Test Prioritization**:

| Track | Dataset & Validation Protocol | Best Verified Result | Core Empirical Finding |
|---|---|---|---|
| **Test Reliability `Q(t)`** (`EXP-Q-001`) | FlakeFlagger (`22,236` tests, `24` Java projects, `811` flaky = `3.65%`), strict 5-fold `GroupKFold` by project | `random_forest` (`balanced` + `isotonic`/`sigmoid`): `FoldMean PR-AUC = 0.1430` (`3.53x` dummy `0.0405`), `FoldMean Brier = 0.0383`, `ECE = 0.0356` | Unseen-project flakiness prediction is noisy; post-hoc calibration cuts probability error cleanly, supporting probabilistic caution (`Q(t)`) over hard blocking. |
| **Change Risk `R(c)`** (`EXP-R-001`) | `1,231` SZZ commits across `5` Defects4J projects (`221` defect-inducing = `17.95%`), global chronological `70/30` (`n=861/370`) & 5-fold `GroupKFold` | **Chronological:** `hist_gbdt` (`diff_only`, uncal) `PR-AUC = 0.4720`, `ROC-AUC = 0.9074`, `ECE = 0.0374`; **Cross-project:** `random_forest` (`diff_plus_history`, `balanced+sigmoid`) `FoldMean PR-AUC = 0.7579`, `FoldROC = 0.9337`, `FoldBrier = 0.0741` | Non-linear tree ensembles beat both linear models (`LogReg PR=0.31–0.37` chrono) and simple churn heuristics (`PR=0.3616` chrono, `0.5878` cross-proj). |
| **Real Prioritisation** (`EXP-P-001` Track 3A) | `141` real Defects4J bugs with pre-existing triggers (`10,567` candidate pairs across `5` projects, real Ant JUnit timings, static AST/graph features from `bug_sha`) | `learned_hist_gbdt_cost_norm`: `R@10%=0.712`, `R@25%=0.832`, `R@50%=0.922`, `APFDc=0.9119`, `TTFF=1.260s`; `dampened_joint`: **`R@10%=0.724`**, `APFDc=0.8896`, **`TTFF=1.221s`** | **Critical falsification of raw `1/D`:** `conceptual_heuristic` (`(R*I*Q)/D`) lost to `relevance_only` (`APFD 0.6334` vs `0.8508`) because raw `1/D` over-amplified sub-10ms tests. Log-dampening cost (`1/(1+log1p(D))`) recovered early recall and beat `relevance_only` on `R@10%/25%/50%` and `APFDc`. |
| **`[SIMULATED JOINT]`** (`EXP-P-001` Track 3B) | `141` bugs x `5` seeds at `2%`, `5%`, `10%` injected FlakeFlagger fail rates + strictly past-only 20-build Binomial `Q_hat(t)` | At `10%` flakiness: `dampened_joint` achieves `R@10%=0.727`, `APFDc=0.8911`, `WastedFlaky=0.023` (vs `0.062` relevance-only, `0.221` risk+rel/D, `0.660` history-only) | Incorporating `Q_hat(t)` cuts wasted flaky failures encountered before first true fault by **63%–92%** relative to non-reliability baselines while preserving top fault recall. |

---

## 2. Detailed Results by Track

### 2.1 Test Reliability `Q(t)` (`EXP-Q-001`)

Full table recorded in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md#exp-q-001-flakeflagger-test-reliability-baseline-qt-under-strict-project-held-out-groupkfold). Key findings:
- **Full vs. static ablation:** Adding `ExecutionTime`, dynamic coverage footprint, and churn windows raised `FoldMean PR-AUC` from `0.0942` (`static`, `LogReg balanced+sigmoid`) to `0.1430` (`full`, `RandomForest balanced+isotonic`).
- **Calibration benefit:** Platt scaling reduced `LogisticRegression` Brier error (`0.1035 -> 0.0396`) and `RandomForest` ECE (`0.0605 -> 0.0356`).

### 2.2 Change-Risk Prediction `R(c)` — Preliminary `EXP-R-001` vs. Remediated `EXP-R-002` (`T-017`)

> **Latest Clean Run (`EXP-R-002`, `2026-12-21`):** Uses `szz_commits_v2.parquet` (`1,132` non-empty commits, `199` buggy, `933` clean, untruncated `--numstat`, `-w -M -C`, comment/blank/pure-insertion filtering, full-repo past-only history, verification-latency-safe `earliest_fixed_ts < committed_ts`). Full details and representative dropped/added/kept commit audit live in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).

- **Honest Delta vs. `EXP-R-001` (no inflation claimed):** Cleaning truncation, empty diffs, and verification-latency leakage **lowered** absolute `PR-AUC` (`RF balanced+sigmoid` pooled `0.4668 → 0.3705`, cross-project `0.7579 → 0.7267` all / `0.6670` `no_bulk`; `churn_heuristic` `0.5878 → 0.5279` / `0.4270`).
- **Bootstrap 95% CIs vs. `churn_heuristic`:** `logistic_regression` does **not** beat `churn_heuristic` (all CIs cross 0). `random_forest` (`balanced+sigmoid`) beats `churn_heuristic` on cross-project (`all`: `[+0.112, +0.219]`; `no_bulk`: `[+0.106, +0.235]`) and pooled `no_bulk` (`[+0.077, +0.373]`).
- **Remaining caveats:** `19.2x` median churn confound persists (`230` vs `12` lines; `23.6%` buggy bulk vs `3.5%` clean); `4/5` projects are low power (`1–3` test positives) in per-project chronological splits; `17.6%` sampled rate exceeds natural `0.90%–1.80%` window rates.

#### Historical Preliminary Table (`EXP-R-001` — Preserved Unchanged per `D-008`)

Verified runs across `1,231` SZZ commits (`Cli` 235/47, `Codec` 174/24, `Csv` 177/27, `Lang` 465/93, `Time` 180/30):

| Feature Set | Model & Calibration | Chrono `PR-AUC` | Chrono `R@20%` | Chrono `Brier` | Chrono `ECE` | Cross-Proj `FoldPR` | Cross-Proj `FoldROC` | Cross-Proj `FoldBrier` |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `diff_plus_history` | `churn_heuristic` (`none`) | 0.3616 | 0.605 | 0.0877 | 0.0724 | 0.5878 | 0.8765 | 0.1210 |
| `diff_plus_history` | `logistic_regression` (`balanced+sigmoid`) | 0.3128 | 0.474 | 0.0895 | **0.0351** | 0.6595 | 0.8889 | 0.0937 |
| `diff_plus_history` | `random_forest` (`none`) | 0.4256 | 0.711 | 0.0745 | 0.0484 | 0.7399 | 0.9276 | 0.0769 |
| `diff_plus_history` | `random_forest` (`balanced+sigmoid`) | 0.4668 | **0.763** | 0.0742 | 0.0517 | **0.7579** | **0.9337** | **0.0741** |
| `diff_plus_history` | `hist_gbdt` (`sigmoid`) | 0.3548 | 0.632 | 0.0800 | 0.0338 | 0.7434 | 0.9325 | 0.0762 |
| `diff_only` | `logistic_regression` (`balanced+sigmoid`) | 0.3748 | 0.632 | 0.0847 | 0.0584 | 0.6693 | 0.8966 | 0.0962 |
| `diff_only` | `random_forest` (`balanced+sigmoid`) | 0.4427 | **0.763** | **0.0711** | 0.0412 | 0.7152 | 0.9273 | 0.0823 |
| `diff_only` | `hist_gbdt` (`none`) | **0.4720** | 0.737 | 0.0730 | 0.0374 | 0.6764 | 0.9276 | 0.0843 |
| `diff_only` | `hist_gbdt` (`sigmoid`) | 0.4399 | **0.763** | 0.0731 | **0.0320** | 0.6953 | 0.9294 | 0.0821 |

**Key Observations:**
1. **`diff_only` vs. `diff_plus_history` divergence:** Because `history` features were derived strictly from commits already inside the sampled `1,231`-commit trace table (sparse across multi-year Apache histories), adding sparse sampled history hurt `HistGBDT` chronologically (`0.4720 -> 0.3944`), whereas `RandomForest` (`balanced+sigmoid`) benefited cross-project (`0.7152 -> 0.7579`). Computing exact history over full Git logs is queued for M3 refinement.
2. **Calibration trade-off:** Sigmoid calibration lowered `HistGBDT` (`diff_only`) ECE to `0.0320` (and `diff_plus_history` to `0.0338`) while slightly decreasing chronological ranking `PR-AUC` due to small-sample isotonic/sigmoid fold effects.

### 2.3 Real Test Prioritisation (`EXP-P-001` Track 3A — 141 Pre-Existing Trigger Bugs)

All static AST/graph relevance scores `I(t, c)` were extracted strictly on pre-fix `bug_sha` trees (with zero post-fix leakage). `17` additional bugs (`Cli`: 8, `Csv`: 1, `Lang`: 1, `Time`: 7) whose only triggers were test classes added alongside the patch are excluded from the primary table and reported in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md).

| Strategy | `R@10%` | `R@25%` | `R@50%` | `APFD` | `APFDc` | `NDCG@10` | `TTFF (s)` |
|---|---:|---:|---:|---:|---:|---:|---:|
| `random` (5-seed avg) | 0.205 | 0.336 | 0.523 | 0.5080 | 0.5378 | 0.1470 | 8.417 |
| `cost_only` (`1/D`) | 0.531 | 0.637 | 0.745 | 0.2390 | 0.7585 | 0.0378 | 2.280 |
| `coverage_only` (`is_d4j_relevant`) | 0.673 | 0.775 | 0.856 | 0.8111 | 0.8736 | 0.4645 | 1.395 |
| `relevance_only` (`I(t,c)`) | 0.710 | 0.812 | 0.868 | 0.8508 | 0.8810 | 0.6873 | 1.296 |
| `conceptual_heuristic` (`(R*I*Q)/D`) | 0.643 | 0.750 | 0.856 | 0.6334 | 0.8424 | 0.2195 | 1.586 |
| `dampened_joint` (`(R*I*Q)/(1+log1p(D))`) | **0.724** | 0.826 | 0.875 | 0.8420 | 0.8896 | 0.6600 | **1.221** |
| `learned_hist_gbdt_prob` (LOPO) | 0.661 | 0.778 | 0.900 | **0.9244** | 0.8804 | **0.7697** | 1.443 |
| `learned_hist_gbdt_cost_norm` (LOPO) | 0.712 | **0.832** | **0.922** | 0.8813 | **0.9119** | 0.7266 | 1.260 |

### 2.4 `[SIMULATED JOINT]` Ablation Under Synthetic Flakiness (`EXP-P-001` Track 3B)

> **Disclosure (`D-003`):** Real Defects4J regression suites (`141` bugs) do not contain flaky tests. Flakiness was injected via semi-synthetic Bernoulli sampling drawn from FlakeFlagger's empirical non-zero failure-rate distribution (`5` random seeds), paired with strictly past-only 20-build Binomial reliability estimates `Q_hat(t)` (`Beta(19, 1)`-smoothed).

Summary at **`10%` simulated flakiness** (`2%` and `5%` logged in full in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md)):

| Strategy | `R@10%` | `R@25%` | `R@50%` | `APFDc` | `TTFF (s)` | `WastedFlaky` ↓ |
|---|---:|---:|---:|---:|---:|---:|
| `random` | 0.205 | 0.336 | 0.523 | 0.5378 | 8.417 | 0.315 |
| `history_only` (`prior_fail_rate`) | 0.497 | 0.605 | 0.726 | 0.7367 | 2.752 | 0.660 |
| `relevance_only` | 0.710 | 0.812 | 0.868 | 0.8810 | 1.296 | 0.062 |
| `risk_relevance_cost` (no `Q`) | 0.643 | 0.750 | 0.856 | 0.8424 | 1.586 | 0.221 |
| `reliability_relevance_cost` (no `R`) | 0.643 | 0.750 | 0.857 | 0.8433 | 1.584 | 0.182 |
| `conceptual_heuristic` | 0.643 | 0.750 | 0.857 | 0.8433 | 1.584 | 0.182 |
| `cost_unaware_joint` (`R*I*Q`) | 0.713 | 0.813 | 0.879 | 0.8827 | 1.291 | **0.011** |
| `dampened_joint` | **0.727** | **0.827** | 0.887 | 0.8911 | **1.217** | 0.023 |
| `learned_hist_gbdt_q_gated` | 0.690 | 0.799 | **0.914** | **0.8950** | 1.329 | 0.023 |

---

## 3. Initial Verdict Against Research Hypotheses (`H1`–`H4`)

- **`H1` (Change risk `R(c)` improves prioritisation over test-history-only):** **Partially corroborated — with an essential structural caveat.** Test-history-only (`history_only`) collapsed under simulated flakiness (`APFDc = 0.7367`, `WastedFlaky = 0.660`), whereas relevance/risk/learned models scored `0.84–0.90 APFDc`. **However**, inside a single commit `c`, multiplying by a commit-level scalar `R(c)` is order-invariant (`reliability_relevance_cost` == `conceptual_heuristic` in single-PR ranking). Change risk `R(c)` only adds marginal ranking signal when used inside non-linear feature interactions (`learned_hist_gbdt`), when disaggregated to file/component level, or when allocating variable CI budgets *across* commits—a core focus for Milestone `M3`/`M4`.
- **`H2` (Test reliability `Q(t)` improves prioritisation over change-relevance-only):** **Supported in `[SIMULATED JOINT]` runs.** Adding `Q_hat(t)` via `cost_unaware_joint` (`0.011` wasted flaky tests), `dampened_joint` (`0.023`), or `learned_hist_gbdt_q_gated` (`0.023`) cut wasted flaky encounters before first fault discovery by **63%–82%** relative to `relevance_only` (`0.062`) without losing budget recall (`R@10% = 0.713–0.727` vs `0.710`).
- **`H3` (Combining risk, relevance, reliability, and cost improves early fault detection under budgets):** **Supported once raw cost division is replaced by cost-dampened or learned ranking.** Raw division `(R*I*Q)/D` underperformed `relevance_only` on real budgets (`R@10% 0.643 vs 0.710`), demonstrating why empirical validation—not trusting an untested baseline formula—was critical. Both `dampened_joint` (`R@10%=0.724–0.727`, `TTFF=1.22s`) and `learned_hist_gbdt_cost_norm` (`R@25%=0.832`, `R@50%=0.922`, `APFDc=0.9119`) outperformed all single-signal baselines.
- **`H4` (Calibrated confidence & selective reruns reduce misleading diagnoses):** **PENDING** (`ml/failure_analysis/` and `ml/explainability/` scheduled for `M5`).

