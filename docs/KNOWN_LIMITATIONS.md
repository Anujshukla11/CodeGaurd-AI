# Known Limitations

This document tracks known architectural, methodological, data, and environmental limitations honestly throughout the project lifecycle.

## 1. Environment & Infrastructure Constraints (Verified 2026-12-18)
- **Severely limited local disk space (`5.59 GB` on `C:`):** Heavy dataset extraction and Java 11 Defects4J execution are offloaded to **Google Colab** (`D-001`). Local execution is restricted to Python analysis, compact datasets, FastAPI, React, and unit tests.
- **OneDrive-synced workspace path:** Keeping the repository in OneDrive (`D-004`) requires storing Python `.venv/` and raw/processed `DATA_DIR` folders outside OneDrive to prevent file locking and cloud quota bloat.
- **Docker workloads unsupported in Colab & local host:** Standard Google Colab does not provide a Docker daemon, and the local machine has no Docker or WSL distro. Consequently, Docker-packaged benchmarks (BugSwarm) cannot be executed in the current setup.

## 2. Dataset & Benchmark Limitations (Verified `T-004`)
- **No unified real-world joint benchmark:**
  - **Defects4J (`v3.0.1`)** explicitly **excludes flaky and broken tests** and manually minimizes bug-fixing patches, omitting benign PR commits.
  - **FlakeFlagger (Zenodo `4450723`)** provides snapshot features and 10,000-run flakiness rates across 24 Java projects (~3.6% flaky), but lacks longitudinal commit-by-commit regression histories.
  - **IDoFT** contains positive-only flaky test rows (`pr-data.csv`, `gr-data.csv`) without negative controls, durations, or an explicit `LICENSE` file in its repo root.
  - **BugSwarm** requires Docker and its REST API (`api.bugswarm.org`) returned connection refused during 2026-12-18 inspection (`DEFERRED`).
- **Simulation disclosure (`D-003`):** Joint reliability-aware prioritization under varying flakiness rates will combine real Defects4J regression suites with an explicitly labeled semi-synthetic flakiness-injection simulation rather than claiming joint real-world observations.
- **Temporal & cross-project leakage risks:** Snapshot features (such as FlakeFlagger's `hIndexModificationsPerCoveredLine_window*`) must use strict **project-held-out** validation; commit-level risk features must obey chronological cutoffs.

## 3. Parsing & Epistemic Scope Limitations (`D-002` & Design)
- **Syntax-level static AST (`tree-sitter-java`):** Without `JaCoCo` XML coverage, static call/dependency matching cannot fully resolve dynamic dispatch or complex cross-package inheritance hierarchies.
- **Java-only initial support:** Multi-language support is out of scope for the core 12-week deliverable.
- **Probabilistic recommendations only:** Risk scores, reliability scores, and failure classifications represent calibrated decision support, never definitive defect proof or root-cause guarantees.

## 4. Empirical & Methodological Limitations Found in M2 (`EXP-R-001`, `EXP-P-001`, 2026-12-20)
- **Within-commit scalar `R(c)` invariance:** In a single commit's ranking `(R(c) * I(t,c) * Q(t)) / D(t)`, a commit-level constant `R(c)` cannot reorder tests relative to `I(t,c) * Q(t) / D(t)`. `R(c)` requires component/file disaggregation, cross-commit adaptive budget sizing, or non-linear tree interactions to affect test ordering directly.
- **Raw `1/D` duration distortion:** Dividing scores by raw test durations (`min_duration = 1e-3s`) amplifies sub-10ms tests by up to `1000x`, lowering `APFD` from `0.8508` (`relevance_only`) to `0.6334` (`conceptual_heuristic`) before cost-dampening (`1/(1 + log1p(D))`) was introduced.
- **Sampled history & pooled chronological split in `EXP-R-001`:** Past commit/author history counters in `EXP-R-001` reflect only the `1,231` SZZ-sampled commits rather than full repository logs, and the global chronological split pools timestamps across 5 projects (with `~18.0%` SZZ-sampled positive prevalence vs natural project rates).
- **Pre-existing vs. patch-added triggers in Defects4J:** `17` of `158` extracted bugs only trigger in test classes added/rewritten during the fix; primary `EXP-P-001` evaluation therefore uses the `141` pre-existing-trigger bugs while reporting `158` separately for transparency.

## 5. Static Architecture Analysis Caveats (`T-020`, 2026-12-23)
- **Bare field-receiver shadowing:** `this.<field>.method()` unambiguously references a declared field, whereas bare `<field>.method()` resolution in `dependency_graph.py` / `method_call_graph` does not track local-variable or formal-parameter shadowing.
- **`call_cohesion_proxy` is NOT LCOM4:** Because `repository_analyzer` does not yet extract per-method field read/write sets, `architecture_intelligence.graph_metrics` exposes connected-component cohesion over internal method calls only (`1.0 - (cc - 1) / (m - 1)`), labeled explicitly as a proxy.
- **Ambiguous overload fan-out:** When a receiver class defines multiple overloads with the same method name, `method_call_graph` connects all matching overloads tagged `provenance="inferred_heuristic"` and `ambiguous_overload=True` rather than claiming exact call-site type resolution.
- **Local free disk space constraint (`4.57 GB` on `C:` as of 2026-12-21; `3.18 GB` before `T-021` temp clones on 2026-12-23):** Optional `RTPTorrent` feasibility work (`T-033`, `EXP-CI-001`, `~5.0 GB` zip on Zenodo) must be extracted in Google Colab, never downloaded locally.
- **Defects4J structural fan-in on `Cli` & single-fault diversity trade-off (`EXP-P-003`, 2026-12-23):** In `Cli`, `237` non-trigger tests share `syntax_direct` `dist=1` edges (vs `75` at `static_relevance_v21 >= 0.80`), so pure hop-based Stage-1 drops `Cli` `R@10%` (`0.343 → 0.197`). Also, `diverse_stage1_pool` significantly raises `CompCov@10%` (`+0.064`, `p_holm=8.5e-4`) while lowering `APFDc` (`-0.020`, `p_holm=2.0e-5`) on predominantly single-trigger bugs (`125/141`).
- **Raw coupling scale mismatch across repos (`EXP-R-003`, 2026-12-23):** Unnormalized `Ca`/`Ce` hurt cross-project generalization (`RF CP-FoldPR 0.6993 → 0.6527` all) because class counts vary sharply across `Csv` vs `Lang`/`Time`; `arch_matched_prod_classes` correlates strongly with both `is_buggy` (`+0.309`) and `total_churn` (`+0.331`). Architecture metrics remain excluded from the primary `R(c)` formula pending reliable cross-project evidence.
- **Persistent SZZ prevalence & churn confounding (`ISS-001`):** `szz_commits_v2.parquet` has `17.58%` sampled positive prevalence (vs `~0.90%–1.80%` natural window rates) and a **`19.2x` median churn confound** (`230` vs `12` lines).
- **Non-interchangeable evidence boundaries (`T-021`):** Evidence for architecture-aware impact analysis (`syntax_h2` recall/noise), component coverage (`CompCov@10%`), and commit defect prediction (`R(c)`) measure distinct capabilities and must never be conflated.

## 6. Test-Reliability Calibration & Sequential Caveats (`T-019`, 2026-12-23)
- **FlakeFlagger lacks chronological CI & runtime-variance sequences:** Track B of `EXP-Q-002` is `[SIMULATED SEQUENTIAL]` from exact per-test empirical rates (`test_results.csv`). Welford runtime-variance tracking is implemented and tested but inactive on FlakeFlagger.
- **1-parameter temperature scaling on `class_weight="balanced"`:** Lacks an intercept offset to reverse balanced prior shifting, causing severe miscalibration (`LogReg FoldLL=0.7440`, `RF FoldLL=0.2230`); it also slightly worsened `HistGBDT cw=None` (`FoldBrier 0.0526 → 0.0541`). This does **not** imply temperature scaling is generally ineffective outside balanced-weight shift.
- **Empirical pass rate ≠ latent reliability (`EXP-Q-002` Track B audit):** `test_results.csv` has `25,790 / 26,765` tests with `NumFailingRuns == 0` and `147` tests with `NumFailingRuns > 0` yet `IsFlaky == 0`. Zero observed failures in finite runs does not establish underlying `q = 1.0`. Track B used `p_emp` as its simulation Bernoulli parameter, mechanically putting `q_true = 1.0` outside open `(0, 1)` Beta credible intervals (`ci_coverage_all = 0.01–0.03`). Controlled simulations should evaluate coverage against known interior `q_latent ∈ (0, 1)`, not swap intervals to `[q_lo, 1.0]` as a "coverage correction."
- **Strong priors (`kappa=20–50`) are overconfident across unseen projects:** `kappa=5` achieved near-nominal `90%` flaky coverage (`0.895` at `n=10`), and `cold_start_ml_prior` did not beat `global_train_base_rate` on `Brier` error (`0.00115 vs 0.00114`).

## 7. `EXP-F-001` Methodological Risks & Pending Verification (`T-023`, 2026-12-23)
- **Simulation only — full experiment NOT yet run:** `ml/failure_analysis/` and `exp_f_001_harness.py` are unit-tested on synthetic fixtures only; real-world effectiveness on CI logs remains unverified (`T-033` on hold).
- **Five-project statistical limit:** `20 seeds × 141 bugs = 2,820` runs per scenario entry (`9` entries / `8` families `S0`–`S7`) across `5` repos MUST NOT be treated as independent real-world observations; between-repository variance remains poorly estimated.
- **Static sole coverers ≠ oracle fault triggers:** Pre-execution `covered_impacted_prod` flags `180` static sole-coverer tests across `90/141` bugs (only `38` overlap actual `fault_tests`), reflecting realistic false-positive conservatism when coverage is static and imperfect.
- **High-frequency intermittent regression limit:** In `S2`/`S3`, a genuinely buggy test that happens to pass on rerun (`Fail → Pass`) triggers `flaky_candidate` (mitigated via `initial_failure_recorded=True`, `requires_review=True`, and `sole_coverer_warning`, NOT solved perfectly by single reruns).
- **Persistent multi-canary burst ambiguity:** Even requiring `canary_min_probes=2` distinct repeating already-failed tests (`Fail → Fail`) during a `≥25%` burst cannot distinguish two simultaneous deterministic regressions (or 1 regression + 1 persistent flaky failure) from a persistent infrastructure outage. Static sole coverers remain protected from downgrade to `environment_related`.
