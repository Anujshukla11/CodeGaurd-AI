# EXP-F-001 Experimental Design — Non-Punitive Flaky-Test Triage & Selective Reruns (`T-023`)

> **Status:** **APPROVED WITH DESIGN AMENDMENTS — IMPLEMENTED / NOT YET EXECUTED (`T-023`)**  
> **Date:** 2026-12-23  
> **Epistemic Status:** All hypotheses, thresholds, and simulation scenarios below are **hypotheses / proposed protocols** — **full `EXP-F-001` run is NOT authorized yet** until implementation, code diff, and unit/adversarial tests are reviewed.

---

## 0. Mandatory Design Amendments (Approved `2026-12-23`)

### A. Statistical Independence & Five-Project Uncertainty
- The full experiment evaluates `20` simulation seeds × `141` bug instances across **`5` repositories** (`Cli=29, Codec=18, Csv=15, Lang=60, Time=19`). **These are NOT `2,820` independent real-world observations!**
- Three distinct sources of variability MUST be separated and reported explicitly:
  1. **Monte Carlo seed variability** (distribution & IQR across the `20` seeds per bug/project).
  2. **Within-project bug-instance variability** (paired comparisons across the exact same `(bug_instance, seed)` pairs; bug-level mean across seeds for paired Wilcoxon/bootstrap).
  3. **Cross-project variability** (separate tables + effect sizes for **every single one of the 5 projects** plus 5-project macro average and `Lang` vs non-`Lang`).
- **Explicit limitation:** With only **`5` repositories**, project-level statistical inference has very low power and wide unobserved between-repo variance. Do **not** use the number of simulation runs (`2,820`) as a substitute for independent projects, and avoid broad population-level generalization claims.

### B. Strict Leave-One-Project-Out (LOPO) Policy Tuning
- For `P4_selective_rerun_calibrated` (and any tuned variant):
  - Hold out one complete project (`Cli`, `Codec`, `Csv`, `Lang`, or `Time`).
  - Grid-search decision thresholds **strictly on the remaining `4` training projects**.
  - Evaluate the frozen selected thresholds on the **untouched** held-out project.
  - **Never** touch held-out project outcomes when choosing thresholds, `kappa`, `decay`, or rerun policy.
- **Fixed vs. tuned parameters (explicitly labeled in `exp_f_001.yaml`):**
  - *Fixed in advance (not tuned on test bugs):* `prior_strength_kappa=5.0` (primary; swept separately as sensitivity `{2, 5, 10, 20}`), `recency_decay=1.0` (primary; swept separately `{0.90, 0.95, 1.0}`), `k_max_reruns=1` (primary; `2` compared as separate fixed policy), `canary_min_observed_fails=3`, `canary_fail_rate_trigger=0.25`.
  - *Tuned via LOPO only (on the 4 training projects):* `rerun_p_flaky_threshold` (`∈ {0.02, 0.05, 0.10, 0.20}`) and `rerun_uncertainty_threshold` (`∈ {0.10, 0.20, 0.35}`), optimizing a documented training-only objective (`false_suppression == 0`, minimal `false_regression_alerts + 0.5 * rerun_cost_frac`).
- **Exact information visible to a policy at each decision point:**
  - *Before running a test:* `static_relevance_v21`, `duration_seconds` (`D(t)`), and `SequentialReliabilityEstimator.estimate()` computed strictly from **prior builds `b < current_build`** (never current outcomes, never `q_latent`!).
  - *After initial test failure:* current-test failure outcome, **so-far-observed** current-build failure count / executed count (strictly causal — NEVER future tests not yet executed!), remaining rerun budget, and prior posterior `(p_flaky_mean, uncertainty_width, evidence_tier)`.
  - *After rerun:* deterministic `Fail→Fail` vs flipped `Fail→Pass` outcome strictly for that already-rerun test.

### C. Mandatory Failure-Safety Invariants (Enforced in Code & Adversarial Tests)
1. Historical flakiness is **never** proof that a current failure is harmless.
2. A genuine repeated failure (`Fail → Fail` on identical code) **must** remain `regression_associated` (or `inconclusive` if a causal suite-wide outage alert fired) — **never** silently dismissed or downgraded because of historical flakiness.
3. `Fail → Fail` must **never** increment flaky evidence `beta` or degrade `Q(t)` (reuses `update_rerun_pair` unchanged).
4. `Fail → Pass` sets classification to `flaky_candidate` while **always preserving `initial_failure_recorded=True`** and `requires_review=True` — **never** erasing the initial failure or labeling it `"confirmed benign"`.
5. A **sole-coverer** test (or any test covering changed code) must **never** be silently removed from regression detection.
6. Reliability estimates inform triage labels and rerun allocation only — **never** act as an unconditional suppression mechanism (`suppressed_without_alert` is forbidden!).

### D. Fair Rerun Budgets & Causal Canary Probe
- All policies evaluate under **identical total budget accounting**: `total_cost = primary_execution_time + rerun_execution_time`, asserted `<= primary_budget + rerun_budget_cap` (except uncapped reference runs explicitly labeled `uncapped_reference`).
- **When requested reruns exceed `rerun_budget_cap`:** the test's initial failure is **NOT** skipped or silently dropped — it is immediately emitted as **`inconclusive`** (with reason `"rerun_budget_exhausted"` and `initial_failure_recorded=True`).
- **Causal canary probe (`P4`):** When *already-executed* tests in the current build reach `>= canary_min_observed_fails` (`3`) AND observed failure rate `>= canary_fail_rate_trigger` (`0.25`), the policy probes **the fastest already-failed test** (strictly chosen from tests that have *already* failed — zero peeking at future tests!). If the canary fails again (`Fail→Fail`) while prior non-fault tests are failing broadly, remaining correlated failures in the current outage burst are labeled `environment_related` (with `initial_failure_recorded=True`) rather than burning the entire rerun budget; if the canary flips (`Fail→Pass`), the outage alert stays `inconclusive` for review without erasing failures.
- **Reporting:** Always report **both** `num_reruns` (count) **and** `rerun_cost_seconds` / `rerun_cost_frac` alongside `primary_cost_seconds`, `total_cost_seconds`, and `total_cost_frac`.

---

## 1. Central Research Question & Exact Hypotheses

**Central RQ (`RQ2` / `H4`):** Can non-punitive flaky-test triage and calibrated selective reruns improve CI decision quality under constrained execution budgets without hiding genuine regressions or wasting execution time?

| ID | Falsifiable Hypothesis | Primary Criterion |
|---|---|---|
| **H4a** | Non-punitive flaky flagging + selective reruns reduce **misleading regression alerts (`WastedFlaky` / false regression diagnoses)** compared with ordinary no-reliability triage. | Paired reduction in false regression alerts per bug/build (Holm-adjusted). |
| **H4b** | Non-punitive triage + selective reruns achieve **equal or zero-regression loss** (`MissedRegressions`, `FalseSuppression`) compared with punitive `I × Q` demotion when a true fault-exposing test is itself flaky (`S2`) or is the **sole coverer** (`S3`). | Non-inferiority / reduction in `FalseSuppression` and `DelayedTTFF`. |
| **H4c** | Budget-aware selective reruns (rerunning only ambiguous failures where posterior uncertainty or flaky-candidate signal justifies the cost) achieve higher **decision-quality per CI second** than blanket "rerun every failure `k` times" or "never rerun." | `Pareto` frontier of `FalseRegressionAlerts` & `MissedRegressions` vs `TotalCICost` (primary + rerun seconds). |
| **H4d** | Weak-prior sequential Beta-Binomial `Q(t)` (`kappa=5`) preserves better **interior latent-reliability credible-interval coverage** and lower false suppression than stronger priors (`kappa=20, 50`) when latent flakiness drifts or starts cold. | Coverage vs known `q_latent ∈ (0, 1)` & Brier error across `n_obs`. |

---

## 2. Core Design Constraints (Reuse & Non-Punitive Rules)

1. **Reuse `ml/test_reliability/sequential.py` (`SequentialReliabilityEstimator`) unchanged** — same conjugate Beta-Binomial posterior, `evidence_tier` (`cold_start` `0`, `low_history` `1–9`, `moderate_history` `10–49`, `established` `≥ 50`), and regression-safe `update_rerun_pair`.
2. **Preserve `Fail → Fail` behavior:** Two failures on identical code record `n_deterministic_fail_events += 1` and **never** increment flaky evidence `beta` or degrade `Q(t)`.
3. **Never automatically demote a test merely because it is flaky:** Execution order preserves relevance/cost priority; reliability informs **post-failure triage and rerun allocation**, not silent exclusion or burying.
4. **Never suppress a genuine regression simply because a test has a flaky history:** A failure with `Fail → Fail` is **always** classified as `regression_associated` (or `inconclusive` if environment alert active), never silenced as `"known flaky"`.
5. **Preserve all existing artifacts:** `EXP-P-001/002/003`, `EXP-P-SIM-002`, `EXP-Q-001/002`, and `EXP-R-001/002/003` remain untouched.

---

## 3. Experimental Data Sources & Strict Real-vs-Simulated Separation

| Layer | Data Source | Status Tag | Purpose |
|---|---|---|---|
| **Test suites, relevance & durations** | `prioritization_candidates_v3.parquet` (`141` pre-existing-trigger Defects4J bugs, `10,567` pairs, real Ant JUnit class timings) | **Empirically Measured** (with `old_line_range` localization caveat) | Real test suite structure, `static_relevance_v21`, real execution costs `D(t)`. |
| **Empirical flaky failure rates** | FlakeFlagger `test_results.csv` non-zero failure rates (`828` `IsFlaky==1` tests) | **Empirically Measured** (rates only; NO CI timestamps) | Realistic heavy-tailed marginal flaky fail-probability sampling pool. |
| **Sequential CI history, flakiness flips, environment outages & reruns** | Controlled Bernoulli/Markov simulator over interior `q_latent ∈ (0, 1)` + explicit environment outage flag | **Simulated** (`[SIMULATED JOINT]`) | Joint failure/rerun outcomes & **known latent reliability** for credible-interval evaluation. |

> **Explicit Ground-Truth Rule (resolving `T-019` Audit):** Controlled simulations assign **explicit interior latent reliability** `q_latent` (e.g., stable tests drawn near `0.995–0.9999` rather than exact `1.0`, flaky tests drawn from FlakeFlagger non-zero empirical fail rates clamped to `[0.001, 0.99]`). Posterior credible-interval coverage is evaluated strictly against **known `q_latent`**, never against finite-sample observed pass rates.

---

## 4. Experimental Scenarios (Including Adversarial Cases)

| Scenario | Suite Flakiness | True Fault-Test Flakiness | Special Condition | Tests What |
|---|---|---|---|---|
| **S0 — Clean reference** | `10%` non-fault tests | `0%` | Non-overlapping upper bound (legacy comparison only) | Upper-bound `WastedFlaky` baseline. |
| **S1 — Uniform overlap** | `5%`, `10%` | Matches suite rate | Random overlap across suite | Typical independent flakiness. |
| **S2 — Adversarial overlap** | `10%` | `25%` of trigger tests are flaky | Flaky triggers fail intermittently on rerun too! | Assumption 2: hiding/suppressing real regressions. |
| **S3 — Sole-coverer flaky regression** | `10%` | **100%** on single-trigger bugs (`125/141`) | Sole fault detector has high historical flip rate (`p_flaky ∈ [0.15, 0.50]`) | Stress-tests false suppression & `I×Q` damage. |
| **S4 — Cold-start unseen test** | `10%` | `25%` | `n_obs = 0` or `1–5` (wide uncertainty, `cold_start` / `low_history`) | Verifies cautious `inconclusive` triage & avoiding overconfident suppression. |
| **S5 — Burst / environment outage** | `10%` | `0%` | Correlated transient outage causing `20%–50%` of suite to fail in 1 build (resolving or persisting on rerun) | Tests 4-way `environment_related` vs `regression_associated` vs `inconclusive`. |
| **S6 — Deterministic regression on flaky test** | `10%` | Flaky history (`n_obs=30, flips=6`) | Fails deterministically (`Fail → Fail`) on current buggy commit | Verifies `Fail→Fail` guard preserves regression detection! |
| **S7 — Non-stationary drift** | `10%` | Shifts `p_flaky: 0.02 → 0.35` mid-stream | Tests `decay ∈ {0.90, 0.95, 1.0}` and `kappa ∈ {2, 5, 10, 20}` | Tests adaptation speed vs variance. |

---

## 5. Baselines & Proposed Policies (Identical Order, Suites & Budgets)

### Prioritisation + Post-Failure Triage Policies
1. **`P0_ordinary_no_reliability`:** Flat `flat_dampened_v21` (strong benchmark preserved from `T-021`) + naive triage (`every failure = regression_associated`, `0` reruns).
2. **`P1_punitive_iq_no_rerun`:** Prioritise with `I × Q_hat(t)` down-weighting (from `EXP-P-SIM-002`) + naive triage (`0` reruns). Measures exact `Missed/Delayed Regression` damage of punitive demotion.
3. **`P2_nonpunitive_flag_no_rerun`:** Flat `flat_dampened_v21` (NO demotion!) + post-failure 4-way cautious flagging using `Q_hat(t)` posterior, `uncertainty_width`, `evidence_tier`, and suite-wide failure rate (outputs `regression_associated`, `flaky_candidate`, `environment_related`, or `inconclusive`). Zero reruns.
4. **`P3_rerun_all_k` (`k=1, 2`):** Flat `flat_dampened_v21` + rerun **every** failed test up to `k` times within rerun budget (upper-bound brute-force baseline).
5. **`P4_selective_rerun_calibrated` (Proposed):** Flat `flat_dampened_v21` (NO demotion!) + rerun **only** failures where:
   - Failure is not already flagged as a suite-wide correlated `environment_related` outage (Wait: if correlated outage suspected, optionally run **1 cheap canary probe** before rerunning dozens of tests!), AND
   - Either `p_flaky_mean` or `uncertainty_width` exceeds policy threshold (swept cleanly across operating points, tuned strictly on **inner training-project folds** — never tuned on test bugs!), AND
   - Remaining rerun budget allows it.
   - Decision rule after `k` reruns:
     - `Fail → Fail` (all deterministic): **`regression_associated`** (also logs `n_deterministic_fail_events += 1`, never degrades `Q(t)`!).
     - `Fail → Pass` (flip observed): **`flaky_candidate`** (*never* `"confirmed benign"` — attaches warning that test is unreliable and needs quarantine review / extra attention if it covers changed code!).
     - Budget exhausted / `cold_start` with single failure / ambiguous outage: **`inconclusive`**.
6. **`P5_combined_twostage_nonpunitive`:** Optional comparison replacing `flat_dampened_v21` with `two_stage_h2_syntax_plus_inferred` (`diverse_within_tier`) + `P4` triage, checking strictly whether Stage-1 pruning frees budget for reruns without losing `S2`/`S3` triggers.

### Execution & Rerun Budgets
- **Primary CI test budgets:** `10%`, `25%`, `50%` of full suite duration (`D_suite`).
- **Rerun budget caps:** `0%` (no reruns), `5%`, `10%`, `20%` of `D_suite` (plus uncapped `k=1` / `k=2` reference points showing exact cost!).

---

## 6. Evaluation Metrics & Exact Definitions

| Metric | Formula / Definition | Direction |
|---|---|---|
| **Fault Detection Rate (`R@B`)** | Fraction of true regression triggers executed and **not falsely suppressed** within total budget `B` (primary + rerun). | Higher ↑ |
| **Time-to-First-Detection (`TTFD`, s & frac)** | Cumulative primary + rerun seconds until first true regression is reported as `regression_associated` (or `inconclusive` — reported separately!). | Lower ↓ |
| **False Regression Alert Rate (`WastedFlaky`)** | Non-regression flaky failures erroneously reported as `regression_associated` before first true regression (or per PR). | Lower ↓ |
| **False Suppression Rate (`FSR`)** | True regression failures **erroneously classified as `flaky_candidate` (suppressed) or dropped beyond budget**. **Target: `0%` on `S6`, minimal on `S2`/`S3`.** | Lower ↓ |
| **Missed Regression Rate (`MRR`)** | Bugs where zero true regressions are surfaced as `regression_associated` or `inconclusive` (i.e. completely missed or buried as flaky). | Lower ↓ |
| **Wasted Rerun Seconds (`RerunCostFrac`)** | Total rerun duration executed / `D_suite`, split into *useful* reruns (resolved a flip or outage) vs *wasted* reruns (confirmed deterministic bug that looked flaky). | Lower ↓ |
| **Total Budget Consumption** | `(primary_time + rerun_time) / D_suite` (asserted `<= B_primary + B_rerun`). | Controlled |
| **4-Way Triage Quality** | `Macro-F1`, per-class precision/recall, full `4×4` confusion matrix (`regression`, `flaky_candidate`, `environment`, `inconclusive`). | Higher ↑ |
| **Triage Probability Calibration** | `Brier`, `LogLoss`, `Adaptive ECE` for calibrated confidence scores attached to each diagnosis. | Lower ↓ |
| **Latent `q_latent` Coverage (`H4d`)** | Empirical fraction of simulation trials where exact Beta credible interval contains **known interior `q_latent`** (split by `evidence_tier`: `cold_start`, `low_history`, `moderate_history`, `established`). | Near nominal `90%` |

---

## 7. Simulation Assumptions, Failure Cases & Leakage Safeguards

### Explicit Assumptions (To Disclose in All Reports)
- Defects4J triggers represent binary fault exposure; real flakiness rates are drawn from FlakeFlagger snapshot proportions (no temporal correlation across real commits except where injected in `S5`/`S7`).
- Rerun cost equals first-run duration `D(t)` (ignores JVM warmup / caching savings — conservative assumption).
- Environment outage threshold (e.g., suite failure share `> τ_env`) is tuned strictly on training folds / synthetic calibration bugs, never on evaluation bugs.
- **No future leakage:** Sequential updater sees ONLY prior builds (`t < current_build`); `Q_hat(t)` before execution uses zero current-build outcomes; policy thresholds are fixed via Leave-One-Project-Out (LOPO) cross-validation.
- **Expected failure cases to report honestly:**
  - High-frequency intermittent bug trigger passing on rerun (`Fail → Pass` on a real regression in `S2`/`S3` — *fundamental epistemic limit of single reruns!*).
  - Single-test environment hiccup masquerading as flaky flip.
  - Exhausted rerun budget on a slow test forcing `inconclusive`.
  - Strong prior (`kappa=20`) slow to detect newly flaky drift (`S7`).

---

## 8. Statistical Methodology & Sensitivity Sweeps

- **Seeds:** `20` independent simulation seeds per scenario × `141` bugs (aggregated to **per-bug mean across seeds** for paired tests so `n=141` respects bug independence, **plus** full seed-level IQR / distribution summary across all 20 seeds!).
- **Breakdowns:** Pooled `n=141`, **5-project macro**, `Lang` (`60`) vs non-`Lang` (`81`), and per-project (`Cli`, `Codec`, `Csv`, `Lang`, `Time`).
- **Paired Tests:** Wilcoxon signed-rank + rank-biserial `r` + paired bootstrap 95% CIs (`n_boot=2000`, resampling unit = `bug_instance`, explicitly noting 5-repo variance caveat) with **Holm-Bonferroni** correction within each metric family.
- **Sensitivity Sweeps:** `prior_strength_kappa ∈ {2, 5, 10, 20}`, `recency_decay ∈ {0.90, 0.95, 1.0}`, `rerun_cap ∈ {0%, 5%, 10%, 20%}`, `k_max_reruns ∈ {1, 2}`.

## 9. Expected Limitations
- Real joint regression + flakiness + CI rerun traces are unavailable locally (`T-033` `RTPTorrent` remains on hold), so `EXP-F-001` evaluates decision-policy trade-offs via **controlled semi-synthetic simulation** rather than real-world production CI logs.
- Cannot prove exact optimal rerun thresholds for arbitrary external projects with different suite runtimes or flakiness base rates.

---
**Approval Required:** Do **not** implement `ml/failure_analysis/`, `ml/explainability/`, or run `EXP-F-001` until this design is reviewed and approved.

