# Progress Log

Chronological development history across meaningful work sessions.

---

## Session 19 — 2026-12-23 (`T-023` Performance & Restart-Safety Patch; `0e8ee3b` Pushed)

- **Objective:** Implement exact `betaincinv` optimization, isolated `EvalCache`, and atomic per-scenario checkpoint/resume for `EXP-F-001` without changing math, seeds, or research design, and without launching the full run.
- **Work Completed:** Verified `0e8ee3b` push (`0 0`), confirmed `0/168` bit mismatches (`beta.ppf` vs `betaincinv`), captured untouched `0e8ee3b` baseline subset, implemented `betaincinv` + `clone()`/`posterior_key()`, `EvalCache`, `_atomic_write_json`, `manifest.json` + per-scenario checkpointing/`--resume`, and `3` new regression tests.
- **Tests Performed:** `pytest -v` -> **`62 passed in 18.47s`**; exact JSON equivalence (`0` numeric/structural diffs); identical `10`-bug `S2` profile **`174.96s → 2.16s`** (projected full run **`104.2 hr → ~1.25 hr`**, peak heap `47.90 MB`).
- **Next Actions:** Commit locally (NOT pushed); await approval before pushing and launching full `EXP-F-001`.

---

## Session 18 — 2026-12-23 (`T-023` Audit Remediation — Local, Full Run Held)

- **Objective:** Resolve all confirmed findings from the `T-023` audit locally on top of `9bda6ec` without launching `EXP-F-001`, pushing commits, rewriting history, or editing prior `EXP-P/Q/R` artifacts.
- **Work Completed:** Removed oracle `bug.fault_tests` leakage from `sole_coverers` (`compute_static_sole_coverers` using `covered_impacted_prod`, `None`/`"unknown"` when unavailable); preserved chronological `prior_history` for `S7` `recency_decay`; redesigned canary state machine (`canary_min_probes=2`, non-freezing ambiguous/budget-blocked handling, canary estimator update, explicit `canary_test_names`/`canary_cost_seconds`); made `exp_f_001.yaml` authoritative (budgets, `ci_level`, `lopo_tuning_budget`, `loss_weights`, `p5_separate_lopo_tuning`, `uncapped_p3_references`, `sensitivity_sweeps`, `--overwrite`, exit-`2` gate, complete metadata); added full `Lang`/non-`Lang`, `q_latent_cov_by_tier`, `triage_quality_per_project`, all-metric seed IQR, and 5-family Holm comparisons; reconciled `EXP_F_001_DESIGN.md`; expanded test suite to `10` `T-023` tests.
- **Tests Performed:** `pytest -v` -> **`59 passed in 14.75s`** (`0` failures, `0` skipped); gate check exited `2`.
- **Next Actions:** Commit remediation locally (NOT pushed); await approval before pushing or running `--approved-full-run`.

---

## Session 17 — 2026-12-23 (`c026ef8` Pushed; `T-023` Impl/Tests Complete; Data Engine Revised)

- **Objective:** Audit and push `c026ef8`, amend `EXP_F_001_DESIGN.md`, implement `T-023` (`ml/failure_analysis/`, `ml/explainability/`, `exp_f_001_harness.py`, gated runner, adversarial/LOPO/budget tests) **without running full `EXP-F-001`**, and revise `REPOSITORY_DATA_ENGINE_PROPOSAL.md` (`D-011`, `D-012`).
- **Work Completed:**
  - Verified `c026ef8` (`0 1`, zero datasets/env, 24 EOL-only untouched `M` files) and pushed cleanly to `origin/main` (`57c82cb..c026ef8`).
  - Amended `EXP_F_001_DESIGN.md` (`A`–`D` safeguards) & revised `REPOSITORY_DATA_ENGINE_PROPOSAL.md` (honest 4-repo primary cohort, `commons-lang` contamination guard, eligibility gates, metadata privacy, label provenance, dep vs co-change).
  - Implemented `ml/failure_analysis/`, `ml/explainability/`, `exp_f_001_harness.py`, `exp_f_001.yaml`, gated `run_exp_f_001.py`, and `5` unit/adversarial tests.
- **Tests Performed:** `pytest -v` -> **`54 passed in 14.61s`**; `run_exp_f_001.py` confirmed gated.
- **Next Actions:** Commit locally (NOT pushed); await approval to run `--approved-full-run` and review revised Data Engine proposal.

---

## Session 16 — 2026-12-23 (`T-019` Audit & Push; `EXP-F-001` Design & Data Engine Proposal)

- **Objective:** Audit `d8b8fe6`, `c3fb543`, `57c82cb` and push strictly those 3 commits; reconcile `EXP-Q-002` tables & statistical coverage interpretation; deliver `EXP-F-001` design (`T-023`) and `Repository Data Engine` architectural proposal without implementing unapproved work.
- **Work Completed:**
  - Audited tracked files, diff, `exp_q_002_results.json` (all `48` Track A runs), `test_results.csv` (`25,790` zero-fail, `147` `NumFailingRuns>0 & IsFlaky==0`), remote safety (`0 3`), and full suite (`49 passed in 16.29s`).
  - Pushed ONLY `d8b8fe6`, `c3fb543`, `57c82cb` (`origin/main` `56c7159..57c82cb`).
  - Reconciled `ML_METHODOLOGY.md`, `EXPERIMENT_LOG.md` (full `full` + `static_plus_churn` tables incl. `LogReg isotonic` & `HistGBDT isotonic`), `EVALUATION_RESULTS.md`, and `KNOWN_LIMITATIONS.md` (4-way reliability/coverage distinction; `SequentialReliabilityEstimator` preserved unchanged).
  - Authored `docs/EXP_F_001_DESIGN.md` (`T-023` design only) and `docs/REPOSITORY_DATA_ENGINE_PROPOSAL.md` (with verified repo licenses/build systems & GitHub API limits; zero downloads, zero deps, zero code).
- **Next Actions:** Commit new audit/design/proposal docs locally (NOT pushed); await approval for `T-023` implementation and Repository Data Engine Phase 1.

---

## Session 15 — 2026-12-23 (`T-021` Clarifications + Push & `T-019` Completed Locally)

- **Objective:** Push authorized `T-021` commits (`4840731`, `56c7159`), document all 5 `T-021` clarifications (`MM44→MM39`, `APFDc` effect distribution, architecture metrics excluded from primary `R(c)`, separated capability claims, SZZ/churn caveats), then complete `T-019` (`EXP-Q-002` + `docs/ML_METHODOLOGY.md`) locally while keeping `T-023`, `T-022`, and `T-033` on hold.
- **Work Completed:**
  - Verified remote fast-forward and pushed `9eefa68..56c7159`; committed clarifications locally as `d8b8fe6`.
  - Implemented `adaptive_expected_calibration_error`, `brier_skill_score`, `safe_log_loss`, `temperature` scaling, and `ml/test_reliability/sequential.py` (+ `2` unit tests).
  - Executed `EXP-Q-002` (`Track A` nested 5-fold `GroupKFold` w/ `n=24` project-level Holm tests; `Track B` `[SIMULATED SEQUENTIAL]` over real FlakeFlagger empirical rates across `kappa ∈ {5, 20, 50}`) and authored `docs/ML_METHODOLOGY.md`.
- **Tests Performed:** `pytest -v` -> **`49 passed in 14.36s`** (`0` failures, `0` skipped).
- **Next Actions:** Pause for calibration review before pushing `d8b8fe6`/`T-019` or starting `T-023`.

---

## Session 14 — 2026-12-23 (`T-021`: `EXP-P-003` & `EXP-R-003`)

- **Objective:** Push approved `T-020` commits safely to `origin/main`, execute `EXP-P-003` (hops `1..4`, provenance-separated two-stage + diversity vs flat baselines, tiered coverage fusion, `Lang`/non-`Lang`, random vs duration ties, multi-method/multi-class subsets) and `EXP-R-003` (strictly pre-commit `commit.parents[0]` architecture-metric ablation), keeping `T-021` local until review.
- **Work Completed:**
  - Verified `origin/main...HEAD` (`0 2`) and pushed `T-020` (`c257963..9eefa68`).
  - Built `prioritization_candidates_v3.parquet` (`10,567` pairs; `syntax_h2`: `93.4%` trigger recall vs `26.9%` non-trigger noise; `co_change`: `34.9%` vs `2.2%`) and `szz_v2_arch_features.parquet` (`1,132/1,132` `parent_ts_le_commit`, `658` matched prod classes) in one pass per repo with read-only-safe cleanup.
  - Implemented `ml/test_ranking/two_stage.py` (+ `2` unit tests), ran `EXP-P-003` and `EXP-R-003`, preserved all prior artifacts untouched, and updated docs (`TASKS.md`, `TESTING.md`, `MODULE_STATUS.md`, `EXPERIMENT_LOG.md`, `EVALUATION_RESULTS.md`, `KNOWN_LIMITATIONS.md`, `PROJECT_STATUS.md`, `HANDOFF.md`, `NEXT_STEPS.md`, `CHANGELOG.md`, `IMPLEMENTATION_LOG.md`).
- **Tests Performed:** `pytest -v` -> **`47 passed in 12.63s`** (`0` failures, `0` skipped).
- **Next Actions:** Pause for review of `T-021` findings before pushing `T-021` or starting `T-019`, `T-023`, `T-022`, or optional Colab `T-033`.

---

## Session 13 — 2026-12-23 (`D-010` Approved & `T-020` Completed)

- **Objective:** Implement adjusted `T-020` (`D-010 Option 2` with qualifications): field-variable→type receiver mapping in `repository_analyzer/` plus lean `architecture_intelligence/` foundation with separated layers, configurable `max_hops`, prod-only metrics, and 3 distinct risk models.
- **Work Completed:**
  - Enhanced `repository_analyzer/{models.py,ast_parser.py,dependency_graph.py}` with `field_type_map`, `this.<field>.m()`, bare `<field>.m()`, `super.m()`, and Pass-1/Pass-2 call resolution preventing duplicate-bare heuristic collisions. Added regression test in `repository_analyzer/tests/test_dependency_graph_and_mapper.py`.
  - Built `architecture_intelligence/{__init__.py,graph_builder.py,graph_metrics.py,impact_and_risk.py}` + `architecture_intelligence/tests/test_architecture_intelligence.py` reusing `repository_analyzer/` entities directly. Kept `co_change_graph` strictly separate (`< cutoff_ts`, bulk skip), downgraded overload ambiguity honestly to `inferred_heuristic`, added configurable `max_hops` (default `2`, tested `1..4`), prod-only `Ca`/`Ce`/Instability/`PageRank`/`Betweenness` + `call_cohesion_proxy`, and 3 strictly distinct risk dataclasses (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`).
  - Added `architecture_intelligence/tests` to `pyproject.toml` `testpaths` and caught a test-fixture package typo (`com.app.web.AuthServiceTest`).
  - Reconciled docs (`TASKS.md`, `MODULE_STATUS.md`, `TESTING.md`, `PROJECT_STATUS.md`, `HANDOFF.md`, `NEXT_STEPS.md`, `IMPLEMENTATION_LOG.md`, `CHANGELOG.md`, `KNOWN_LIMITATIONS.md`, `README.md`).
- **Tests Performed:** `pytest -v` -> **`45 passed in 11.97s`** (`0` failures, `0` skipped across all 5 test packages).
- **Next Actions:** Pause for review after `T-020`; proceed to `T-021` (`EXP-P-003` & `EXP-R-003`), `T-019`, `T-023` (`EXP-F-001`), or optional time-boxed Colab `T-033` (`EXP-CI-001`).

---

## Session 12 — 2026-12-23 (`T-018.1` Research Reassessment)

- **Objective:** Perform forensic root-cause analysis of `EXP-R-002`, `EXP-P-002`, and `EXP-P-SIM-002` before `T-020`; compare alternative methods with verified literature; propose `D-010`. No code, models, or experiment results altered.
- **Work Completed:**
  - Verified root causes directly on `prioritization_candidates_v2.parquet` and `szz_commits_v2.parquet`: `44.7%` ties broken by duration (`0.710` vs `0.679` random ties), `Lang` `42.6%` share (`0.908` vs `0.564` non-`Lang`), `125/141` single-trigger bugs, triggers `2.26x` slower median (`0.0385s vs 0.0170s`), `1+log1p(D)` median `1.0169`, `Cli` `312/316` non-triggers jumping to `0.85` under `hybrid_static_cov`, `0` triggers at `dist=3–4` (`1,317` false positives), and `Spearman(total_churn, is_buggy)=+0.4623`.
  - Verified primary literature (`Da Costa 2017`, `Rosa 2021`, `Ren 2004`, `Gligoric 2015`, `Legunsen 2017`, `Miranda 2018`, `Spieker 2017`, `Bertolino 2020`, `Mattis 2020 RTPTorrent`, `Elbaum 2014`, `Bagherzadeh 2022`).
  - Created `docs/RESEARCH_REASSESSMENT.md`, logged **proposed** `D-010` in `docs/DECISION_LOG.md`, and updated `TASKS.md`, `PROJECT_STATUS.md`, `HANDOFF.md`, `NEXT_STEPS.md`.
- **Next Actions:** Await Project Owner decision on `D-010` (and optional `RTPTorrent` Colab extract) before beginning adjusted `T-020`.

---

## Session 11 — 2026-12-23 (`T-018`)

- **Objective:** Confirm `R(c)` evaluation protocol roles + held-out fold audit (`exp_r_002_fold_audit.json`), resolve `ISS-003` & `ISS-004`, run fair `EXP-P-002` & multi-scenario `[SIMULATED JOINT]` `EXP-P-SIM-002` with paired Wilcoxon/Holm/bootstrap statistics, and pause for review before `T-020`.
- **Work Completed:**
  - Confirmed `R(c)` protocol roles (Primary = pooled chrono all, Gen. = cross-proj `GroupKFold` all, Sensitivity = `no_bulk`, Diagnostic = per-project chrono) and generated exact held-out fold audit (`RF bal+sig` beats churn on 5/5 held-out repos, spread `0.5968` `Csv` to `0.8335` `Codec`).
  - Created `ml/common/stats.py` (`paired_comparison_stats`, `holm_bonferroni_adjust`), upgraded `ml/test_ranking/ranker.py` (`PointwiseTestRanker`, feature subsetting, `cost_mode`, `hybrid_static_cov*`), upgraded `benchmark/evaluation/flakiness_simulator.py` (`allow_flaky_fault_tests=True`, `S0`/`S1`/`S2`), and rebuilt `prioritization_candidates_v2.parquet` (`non_trigger` noise `62.4% → 55.2%`).
  - Executed `EXP-P-002` & `EXP-P-SIM-002` preserving all prior JSONs intact: fair `static_only` reversed `EXP-P-001` (`dampened_joint` beat `pointwise_hist_gbdt`), raw `1/D` lost significantly (`p_holm=0.0119` `R@10%`), `dampened_joint` vs `relevance_only` was **n.s.** (`p_holm=0.50`), and `S2` adversarial overlap shrunk `WastedFlaky` cut from `-72%` (`S0`) to `-43%` (`S2`).
- **Tests Performed:** `pytest -v` -> **`40 passed in 19.71s`** (`0` failures, `0` skipped).
- **Next Actions:** Pause for user review of `T-018` findings before beginning `T-020` (`architecture_intelligence/`).

---

## Session 10 — 2026-12-21 (`T-017`)

- **Objective:** Remediate SZZ label/truncation issues (`ISS-001`) and verification-latency temporal leakage (`ISS-002`), audit v1 vs. v2 labels quantitatively, evaluate 3 protocols (`per-project`, `pooled`, `cross-project`) in `EXP-R-002` without altering `EXP-R-001`, and verify with regression tests.
- **Work Completed:**
  - Upgraded `benchmark/defects4j/szz_and_analyzer.py` (`is_meaningful_code_line`, `parse_numstat_output`, `-w -M -C`, pure-insertion skipping, `committer-time < fixed_ts` guard).
  - Upgraded `ml/change_risk/{features.py,pipeline.py}` (mandatory `label_available_ts_col` guard raising `ValueError` if missing, `earliest_fixed_ts < current_ts`, `evaluate_per_project_chronological`, `bootstrap_pr_auc_delta_ci`) + added regression tests (`ml/tests/test_change_risk.py`, `benchmark/tests/test_szz_and_analyzer.py`).
  - Built `szz_commits_v2.parquet` (`1,132` non-empty commits, `199` buggy, `37` empty clean dropped) + `szz_v1_vs_v2_audit.json` (`45` dropped, `23` added, `176` kept; residual `19.2x` median churn confound documented; `11/158` bugs lost all blame targets).
  - Executed `EXP-R-002` across `all_commits` and `no_bulk_commits` (`EXP-R-001` preserved intact): `RF balanced+sigmoid` CP-FoldPR `0.7267` all / `0.6670` `no_bulk`, beating `churn_heuristic` with positive 95% CIs (`[+0.112, +0.219]`, `[+0.106, +0.235]`); `logistic_regression` CIs crossed 0.
- **Tests Performed:** `pytest -v` -> **`37 passed in 26.41s`** (`0` failures, `0` skipped).
- **Next Actions:** Pause for user review of `T-017` findings and final `R(c)` protocol choice before starting `T-018` or `T-020`.

---

## Session 9 — 2026-12-21

- **Objective:** Perform full read-only audit of code, Git, datasets, and experiment claims; apply approved Decisions `D-005`–`D-009`; create `AGENTS.md` and concrete task backlog (`T-016`–`T-032`); execute first increment `T-016` (`ISS-005` `repository_analyzer/` fixes).
- **Work Completed:**
  - Direct audit discovered `ISS-001`–`ISS-006` (B-SZZ `12.9x` size confound, `50k` truncation, verification-latency leakage, mixed static/coverage comparison, optimistic simulator bias, `imports_pkg` cliques, missing `AGENTS.md`, `4.57 GB` free disk).
  - Created root `AGENTS.md`; logged approved `D-005`–`D-009`; added `RQ5`; marked `EXP-R-001` & `EXP-P-001` as *historical preliminary baselines* without erasing them; updated `SYSTEM_ARCHITECTURE.md`, `ROADMAP.md`, `MILESTONES.md`, `TASKS.md`, `README.md`, `ISSUES.md`, `RISKS.md`.
  - Implemented `T-016` (`repository_analyzer/{models.py,ast_parser.py,dependency_graph.py}`): extracted field/param/return/`throws` types, `@Override`, overload-safe `signature_key`, edge provenance (`syntax_direct` / `inferred_heuristic` / `package_wildcard`), defaulted `include_wildcard_imports=False`, ignored wildcard-only edges in BFS propagation, and guarded unqualified self-method calls. Added 2 unit tests (`ISS-005` marked `RESOLVED`).
- **Tests Performed:** `pytest -v` -> **`35 passed in 25.56s`** (`0` failures, `0` skipped).
- **Next Actions:** Proceed to `T-017` (fix `ISS-001` & `ISS-002`, run `EXP-R-002`), then `T-018`, then `T-020` (`architecture_intelligence/`).

---

## Session 8 — 2026-12-20

- **Objective:** Unpack the Phase-2 Colab Defects4J trace exports, implement leak-free SZZ commit labeling & pre-fix AST candidate construction, execute `EXP-R-001` & `EXP-P-001`, verify tests, and close Milestone **M2**.
- **Work Completed:**
  - Unpacked Colab `drive-download-20261220T190804Z-1-001.zip` into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\` (`17` `metadata_full/*_full.csv`, `5` `*_bug_traces.parquet` totaling `158` bugs with real Ant JUnit timings, `141` with pre-existing trigger classes).
  - Implemented `benchmark/defects4j/szz_and_analyzer.py`, `scripts/build_defects4j_benchmarks.py`, and 2 unit tests (`benchmark/tests/test_szz_and_analyzer.py`), filtering synthetic `D4J_*` commits and using upstream bare clones + `git blame --porcelain` SZZ to build `szz_commits.parquet` (`1,231` commits) and `prioritization_candidates.parquet` (`10,567` pre-fix AST pairs).
  - Executed `EXP-R-001` (`scripts/run_exp_r_001.py` -> `HistGBDT` `diff_only` chronological `PR-AUC=0.4720`; `RandomForest` cross-project `FoldMean PR-AUC=0.7579`).
  - Removed label leakage from `history_only` simulation in `run_exp_p_001.py`, added cost-dampened scoring `dampened_joint` (`(R*I*Q)/(1+log1p(D))`) in `ml/test_ranking/ranker.py`, and ran verified `EXP-P-001` across Track 3A (`141` real bugs + `158` reference) and Track 3B (`[SIMULATED JOINT]` at `2%`, `5%`, `10%` flakiness).
  - Created `docs/EVALUATION_RESULTS.md` and synchronized `EXPERIMENT_LOG.md`, `DATA_DICTIONARY.md`, `KNOWN_LIMITATIONS.md`, `MODULE_STATUS.md`, `TESTING.md`, `TASKS.md` (`T-008` COMPLETED), `MILESTONES.md` (`M2` COMPLETED), `PROJECT_STATUS.md`, `HANDOFF.md`, `NEXT_STEPS.md`, and `README.md`.
- **Tests and Checks Performed:**
  - `pytest -v`: **`33 passed in 24.71s`** after final `ranker.py` edit.
  - `scripts/build_defects4j_benchmarks.py`, `scripts/run_exp_r_001.py`, `scripts/run_exp_p_001.py`: all exited `0`.
- **Next Actions:** Discuss and kick off Milestone `M3` (`T-009` full-history/component `R(c)` & tuned `Q(t)` + `ML_METHODOLOGY.md`, `T-010` statistical tests & cross-PR budgets, and planning `T-011` failure analysis & explainability).

---

## Session 7 — 2026-12-20

- **Objective:** Implement `benchmark/evaluation/`, `ml/change_risk/`, and `ml/test_ranking/` locally in parallel while user runs Cell 4 of `defects4j_trace_extractor.ipynb` in Colab.
- **Work Completed:**
  - Updated `defects4j_trace_extractor.ipynb` to be self-contained for fresh Colab runtimes.
  - Implemented `benchmark/evaluation/` (`ranking_metrics.py`, `flakiness_simulator.py`), `ml/change_risk/` (`features.py`, `pipeline.py`), and `ml/test_ranking/` (`ranker.py`), plus 8 unit tests.
  - Synchronized module and project-memory documentation.
- **Next Actions:** Ingest user's exported Colab `traces/*.parquet` files and execute `EXP-R` (Change Risk) and `EXP-P` (Prioritisation & Ablations).

---

## Session 6 — 2026-12-20

- **Objective:** Unpack user's Colab Defects4J exports (`854` metadata rows + `pilot_summary.parquet`), implement `benchmark/defects4j/`, and prepare the Phase-2 trace/duration extractor.
- **Work Completed:**
  - Unpacked all 17 `*_bugs.csv` (`854` rows, 0 nulls) and `pilot_summary.parquet` (`Lang` bugs 1, 3, 4) into `%LOCALAPPDATA%\codeguard-ai\data\defects4j\`.
  - Verified Defects4J `v3.0.1` `Project.pm` and `Utils.pm` (`D4J_DEBUG=1` required to print Ant JUnit timing logs; `bug.id` ordered newest-to-oldest).
  - Implemented `benchmark/defects4j/loader.py`, `benchmark/tests/test_defects4j_loader.py`, and `benchmark/colab/defects4j_trace_extractor.ipynb`.
  - Updated `DATA_DICTIONARY.md`, `MODULE_STATUS.md`, `PROJECT_STATUS.md`, `IMPLEMENTATION_LOG.md`, `TESTING.md`, `HANDOFF.md`, `NEXT_STEPS.md`, and `CHANGELOG.md`.

---

## Session 5 — 2026-12-20

- **Objective:** Fix the Colab Java 11 `PATH` error, inspect FlakeFlagger CSVs, implement `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/`, and run `EXP-Q-001` (`T-008a`).
- **Work Completed:**
  - Diagnosed Colab error (`Java 11 is required!`) against `rjust/defects4j v3.0.1` (`Constants.pm` line 230 checks `java -version` from `PATH`); updated `defects4j_pilot_colab.ipynb` to set Java 11 via `update-alternatives` and prepend `$JAVA_HOME/bin` to `PATH`.
  - Downloaded & MD5-verified Zenodo `4450723` summary CSVs (`Project_Info.csv`, `test_results.csv`, `test_features.csv`) plus official `AlshammariA/FlakeFlagger` `processed_data.csv` (`22,236` tests, `24` projects, `811` flaky tests) into `%LOCALAPPDATA%\codeguard-ai\data\flakeflagger\`.
  - Discovered Zenodo `test_features.csv` `flaky` column only marks 205 `IDFlakies`/`DeFlaker` tests whereas `processed_data.csv` + `test_results.csv` contain all `811` rerun-verified flaky tests (`810/811` exact join match across all `24` projects).
  - Implemented `ml/common/metrics.py`, `benchmark/flakeflagger/loader.py`, `ml/test_reliability/pipeline.py`, `scripts/run_exp_q_001.py`, `experiments/configurations/exp_q_001.yaml`, and 8 new unit tests (`ml/tests/` & `benchmark/tests/`).
  - Executed `EXP-Q-001` (18 configurations across `full` & `static` feature sets) and updated `DATA_DICTIONARY.md`, `EXPERIMENT_LOG.md`, `MODULE_STATUS.md`, `TESTING.md`, `IMPLEMENTATION_LOG.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`, `HANDOFF.md`, `NEXT_STEPS.md`.
- **Tests and Checks Performed:**
  - `pytest -v` in `%LOCALAPPDATA%\codeguard-ai\venv`: **`21 passed in 23.95s`**.
  - `run_exp_q_001.py`: 18 runs succeeded (`FoldMean PR-AUC = 0.1430` best vs. `0.0405` dummy; `FoldMean Brier = 0.0383`, `ECE = 0.0356`).
- **Next Actions:** Integrate user's Colab Defects4J pilot exports (`T-008b`) into `benchmark/defects4j/` and begin `EXP-R` Change-Risk baseline (`T-009`).

---

## Session 4 — 2026-12-18

- Implemented Component 1 (`repository_analyzer/`, `T-007`) and 11 tests (`13 passed in 4.75s`, `b7d6355`).

---

## Sessions 1–3 — 2026-12-18

- Completed Milestone M1 (`T-001`–`T-006`): repo scaffold, `D-000`–`D-004`, literature review, dataset inspection, `EXPERIMENTS.md`, external `.venv`, and Colab bridge.
