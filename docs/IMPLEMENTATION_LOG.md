# Implementation Log

This document records verified engineering implementation work, tests run, and technical notes per module.

## 2026-12-23 — `T-023` Performance Optimization & Restart-Safety Patch (Local, Full Run Still Held)

- **Modified Files (on top of pushed `0e8ee3b`; zero edits to `EXP-P/Q/R` artifacts or `run_exp_q_002.py`):**
  - `ml/test_reliability/sequential.py`: Replaced scalar `scipy.stats.beta.ppf` with bit-identical `scipy.special.betaincinv` (`0/168` edge-case mismatches, `17.9×` faster standalone); added `clone()` and `posterior_key()`.
  - `benchmark/evaluation/exp_f_001_harness.py`: Added non-global `EvalCache` caching immutable prior `ReliabilityEstimate` snapshots + cloned estimator prototypes, static coverer/duration metadata, ranked `ordered_tests` tuples, and unchanged post-build posteriors.
  - `scripts/run_exp_f_001.py`: Added `_atomic_write_json` (temp file + `fsync` + `os.replace`), per-scenario checkpointing (`exp_f_001_ckpt_v1`), `--checkpoint-dir`, `--resume` with full config/dataset/Git-SHA/schema compatibility validation, refusal to clobber existing checkpoints on non-resume, and `"run_status": "complete"`.
  - `ml/tests/test_sequential_reliability.py` (+1 test) & `ml/tests/test_failure_analysis_and_exp_f_001.py` (+2 tests).
- **Verification:** `pytest -v` -> **`62 passed in 18.47s`**; exact JSON equivalence vs unoptimized `0e8ee3b` (`0` numerical/structural diffs; only 4 expected metadata/status fields); identical `10`-bug `S2` profile core dropped **`174.96s → 2.16s` (`80.8×`)**, full-run projection **`104.2 hr → ~1.25 hr`** (incl. `~99s` bootstrap). **Full `EXP-F-001` NOT launched.**

---

## 2026-12-23 — `T-023` Audit Remediation (Local, Full Run Still Held)

- **Remediated Files (on top of `9bda6ec`; zero edits to `sequential.py` or prior `EXP-P/Q/R` artifacts):**
  - `benchmark/evaluation/exp_f_001_harness.py`: Removed oracle `bug.fault_tests` from `sole_coverers` via `compute_static_sole_coverers` (strictly pre-execution `covered_impacted_prod`, `None`/`"unknown"` when unavailable); added chronological `prior_history` sequences (`oldest -> newest`) fixing `S7` `recency_decay`; added `tune_lopo_policy_thresholds` supporting independent `P4`/`P5` LOPO tuning, `ci_level`, YAML `loss_weights`/`p5_two_stage_config`, and `seed`; tracked both `ttfd_seconds` (`regression_associated`) & `ttfd_surfaced_seconds`; disclosed `classes_present_in_macro_f1`/`classes_excluded_zero_support` + `per_class` + `diagnosis_correctness_*`.
  - `ml/failure_analysis/triage.py`: Enforced `VALID_POLICY_NAMES`; added `is_sole_coverer: bool | None` (`sole_coverer_status`); upgraded canary probe to `canary_min_probes=2` distinct already-failed un-rerun tests; stopped ambiguous/budget-blocked canaries from freezing subsequent failures; updated each canary's own `estimator`; separated `rerun_cost_seconds` (own) from `canary_cost_seconds` / `canary_test_names`; retained static sole coverers as `regression_associated` even during confirmed burst outage.
  - `ml/explainability/evidence.py`: Exposed `sole_coverer_status`, `canary_test_name`, `canary_test_names`, `canary_cost_seconds`, and `suspected_env_outage`.
  - `experiments/configurations/exp_f_001.yaml` & `scripts/run_exp_f_001.py`: Authoritative YAML consumption (`primary_budgets`, `rerun_budget_caps`, `ci_level`, `lopo_tuning_budget`, `lopo_loss_weights`, `p5_separate_lopo_tuning`, `p5_two_stage_config`, `canary_min_probes`, `intermittent_regression_prob`, `uncapped_p3_references`, `sensitivity_sweeps`); persisted `q_latent_cov_by_tier`, `lang_only`/`non_lang`, `triage_quality_per_project`, all-metric `seed_distribution_iqr`, 5-family Holm comparisons, `git_sha`/dataset SHA-256/`timestamp_utc` metadata; `--overwrite` guard; gate exits `2`.
  - `ml/tests/test_failure_analysis_and_exp_f_001.py`: Expanded from `5` to `10` comprehensive tests covering oracle-leakage invariance, `P0` vs `P1`, `P2` non-sole/unknown/burst, `P3` `k=1/k=2` capped & uncapped, multi-canary/duplicate-skip/reversed-order/ambiguous/budget-blocked/cost-attribution, `S6`/`S7` chronological decay, separate `P4`/`P5` LOPO, all 4 explanation classes, determinism, YAML consumption, gate, overwrite protection, and metadata.
- **Verification:** `pytest -v` -> **`59 passed in 14.75s`** (`0` failures, `0` skipped); `run_exp_f_001.py` exits `2` at gate (**full experiment NOT launched**).

---

## 2026-12-23 — `T-023` Failure Analysis, Explainability & `EXP-F-001` Harness (Full Run Held)

- **Added Files (zero edits to `sequential.py` or prior `EXP-P/Q/R` artifacts):**
  - `ml/failure_analysis/{__init__.py, triage.py}`: `PolicyConfig`, `FailureContext`, `CausalOutageState`, `TriageDecision`, `triage_single_failure`, `run_build_triage` (`P0`–`P5`, runtime invariants ensuring `initial_failure_recorded=True`, `suppressed_without_alert=False`, `Fail→Fail` preserves `regression_associated` & `Q(t)`, causal canary probe on already-failed tests only, budget exhaustion -> `inconclusive`).
  - `ml/explainability/{__init__.py, evidence.py}`: LLM-independent `ExplanationRecord`, `explain_triage_decision`, `explain_ranking_decision`.
  - `benchmark/evaluation/exp_f_001_harness.py`: `S0`–`S7` controlled simulator (known interior `q_latent ∈ (0,1)`), `evaluate_episode_policy`, strict `tune_lopo_p4_thresholds` (assertion blocking held-out project), `compute_triage_macro_metrics`, `paired_policy_summary`.
  - `experiments/configurations/exp_f_001.yaml` (fixed vs LOPO-tuned labeled explicitly) & gated `scripts/run_exp_f_001.py` (`--approved-full-run` required).
  - `ml/tests/test_failure_analysis_and_exp_f_001.py` (`5` adversarial, budget, canary, LOPO, explainability & mini-harness tests).
- **Verification:** `pytest -v` -> **`54 passed in 14.61s`** (`0` failures, `0` skipped); `run_exp_f_001.py` exited safely at its gate (**full experiment NOT launched**).

---

## 2026-12-23 — Nested Calibration, Sequential `Q(t)` & `ML_METHODOLOGY.md` (`T-019`)

- **Added / Modified Files:**
  - `ml/common/metrics.py`: Added `adaptive_expected_calibration_error`, `brier_skill_score`, `safe_log_loss`, and included `log_loss` + `adaptive_ece` in `classification_and_calibration_metrics`.
  - `ml/test_reliability/{pipeline.py, sequential.py}`: Added 1-param `temperature` scaling (`fit_temperature_scaler`, `apply_temperature_scaler`) and `SequentialReliabilityEstimator` (conjugate Beta-Binomial updater, credible intervals, `evidence_tier`, regression-safe `update_rerun_pair`, Welford online runtime stats).
  - `ml/tests/test_sequential_reliability.py` (`2` tests).
  - `experiments/configurations/exp_q_002.yaml`, `scripts/run_exp_q_002.py`, `experiments/results/exp_q_002_results.json` (`EXP-Q-001` untouched).
  - `docs/ML_METHODOLOGY.md`: Complete verified ML/calibration/evaluation reference.
- **Verification:** `pytest -v` -> **`49 passed in 14.36s`** (`0` failures, `0` skipped). `T-021` (`4840731`, `56c7159`) pushed cleanly to `origin/main`; `d8b8fe6` & `T-019` kept local pending review.

---

## 2026-12-23 — `EXP-P-003` Two-Stage Selection & `EXP-R-003` Pre-Commit Arch Ablation (`T-021`)

- **Added / Modified Files:**
  - `ml/test_ranking/two_stage.py` & `ml/tests/test_two_stage_ranking.py` (`2` unit tests): `CandidateArchRecord`, `classify_stage1_tier` (non-discard fallback, separated `syntax_direct`/`inferred_heuristic`/`cochange_separate`/tiered coverage), `rank_two_stage` (`ordinary`, `dampened`, `diverse_within_tier`, `diverse_stage1_pool`), `affected_component_coverage_at_budget`.
  - `scripts/{build_t021_arch_datasets.py, run_exp_p_003.py, run_exp_r_003.py}`.
  - `experiments/configurations/{exp_p_003.yaml, exp_r_003.yaml}` & `experiments/results/{exp_p_003_results.json, exp_r_003_results.json}`.
  - External datasets written (no prior files overwritten): `prioritization_candidates_v3.parquet` (`10,567` rows) & `szz_v2_arch_features.parquet` (`1,132` rows, `parent_ts_le_commit=1132/1132`, `658` matched pre-commit prod classes).
- **Verification:** `pytest -v` -> **`47 passed in 12.63s`** (`0` failures, `0` skipped). `T-020` pushed cleanly to `origin/main` (`c257963..9eefa68`); **`T-021` kept local pending review.**

---

## 2026-12-23 — Receiver Mapping & `architecture_intelligence/` Foundation (`T-020`)

- **Added / Modified Files:**
  - `repository_analyzer/{models.py,ast_parser.py,dependency_graph.py}`: Added `JavaClass.field_type_map`, `_extract_primary_type_name`, `_extract_field_info`, `_format_call_target` (preserving `this`, `super`, `this.<field>`, `<ident>`), and two-pass call resolution eliminating duplicate-bare heuristic collisions.
  - `architecture_intelligence/__init__.py`: Clean public exports.
  - `architecture_intelligence/graph_builder.py`: `ArchitectureGraph` reusing `build_dependency_graph` (`edge_layer`/`edge_layers`/`is_test_edge`), overload-safe `method_call_graph` (downgrading ambiguous overloads to `inferred_heuristic`), prod-only `package_graph`, `test_to_prod_edges`, and separate temporal-cutoff `co_change_graph` (`< cutoff_ts`, bulk skip, `provenance="historical_cochange"`).
  - `architecture_intelligence/graph_metrics.py`: Prod-only, non-wildcard `ComponentMetrics` (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`, `call_cohesion_proxy`, complexity stats, direct/all test link counts).
  - `architecture_intelligence/impact_and_risk.py`: Priority-ordered configurable-hop `analyze_change_impact` (default `max_hops=2`, tested `1..4`) returning `ImpactReport` with exact paths, provenance, separate `co_change_candidates`, and `stage1_candidate_tests`; 3 strictly distinct dataclasses (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`) with `missing_inputs` disclosure.
  - `pyproject.toml`: Added `architecture_intelligence/tests` to `testpaths`.
  - Tests: added 1 test in `repository_analyzer/tests/test_dependency_graph_and_mapper.py` + 4 tests in `architecture_intelligence/tests/test_architecture_intelligence.py`.
- **Verification:** `pytest -v` -> **`45 passed in 11.97s`** (`0` failures, `0` skipped); zero new third-party dependencies added.

---

## 2026-12-23 — Fair Prioritisation, Adversarial Flakiness Sim & Stats (`T-018`)

- **Added / Modified Files:**
  - `ml/common/{stats.py, __init__.py}`: `paired_comparison_stats` (Wilcoxon signed-rank, rank-biserial `r`, paired bootstrap CI) & `holm_bonferroni_adjust`.
  - `ml/test_ranking/{ranker.py, __init__.py}`: `PointwiseTestRanker` (alias `LearnedTestRanker`), `feature_columns` restriction, `cost_mode` (`none`/`raw`/`dampened`), `hybrid_static_cov*`.
  - `benchmark/evaluation/flakiness_simulator.py`: `allow_flaky_fault_tests=True` default, `fault_flaky_rate`, `scenario_name`, `flaky_fault_tests`.
  - `scripts/{build_candidates_v2.py, run_exp_p_002.py}`, `experiments/configurations/exp_p_002.yaml`, `experiments/results/{exp_r_002_fold_audit.json, exp_p_002_results.json}`.
  - Tests added in `ml/tests/{test_common_metrics.py, test_test_ranking.py}` and `benchmark/tests/test_ranking_metrics_and_simulator.py`.
- **Verification:** `pytest -v` -> **`40 passed in 19.71s`**; all prior result artifacts untouched.

---

## 2026-12-21 — SZZ v2 Audit, Verification-Latency Fix & `EXP-R-002` (`T-017`)

- **Modified / Added Files:**
  - `benchmark/defects4j/szz_and_analyzer.py`: Added `is_meaningful_code_line`, `parse_numstat_output`, `-w -M -C`, pure-insertion skip default, and `committer-time < fixed_ts` guard.
  - `ml/change_risk/{features.py, pipeline.py, __init__.py}`: Added mandatory `label_available_ts_col` verification-latency guard (`ISS-002`), `COMMIT_HISTORY_FEATURE_COLUMNS`, precomputed numstat support, `evaluate_per_project_chronological`, and `bootstrap_pr_auc_delta_ci`.
  - `scripts/{build_szz_v2_and_audit.py, run_exp_r_002.py}`, `experiments/configurations/exp_r_002.yaml`, `experiments/results/{szz_v1_vs_v2_audit.json, exp_r_002_results.json}`.
  - `ml/tests/test_change_risk.py` & `benchmark/tests/test_szz_and_analyzer.py`: Updated leakage test (previously encoded instant bug discovery) and added 2 new regression tests.
- **Verification:** `pytest -v` -> **`37 passed in 26.41s`**; `EXP-R-001` & `szz_commits.parquet` untouched.

---

## 2026-12-21 — `repository_analyzer/` v2 Contract, Overload & Provenance Fixes (`T-016`, `ISS-005`)

- **Modified Files:**
  - `repository_analyzer/models.py`: Added backward-compatible fields `parameter_types`, `return_type`, `thrown_types`, `is_override`, `signature` (+ `signature_key` property) on `JavaMethod`, `field_types` on `JavaClass`, and `signature` (+ `signature_key`) on `ChangedMethodRecord`.
  - `repository_analyzer/ast_parser.py`: Extracted field declaration types (incl. generic type arguments), formal parameter types, return types, `throws` clauses, `@Override`, and overload signatures; switched `map_diff_to_methods` deduplication to `signature_key`.
  - `repository_analyzer/dependency_graph.py`: Added `field_type`, `param_type`, `return_type`, `throws_type`, `overrides`, `provenance` / `provenances` tags (`syntax_direct` > `inferred_heuristic` > `package_wildcard`), defaulted `build_dependency_graph(include_wildcard_imports=False)`, ignored wildcard-only edges in `compute_impact_distances`, and prevented unqualified self-method calls from linking to same-package peers.
  - `repository_analyzer/tests/{test_ast_parser.py, test_dependency_graph_and_mapper.py}`: Added 2 comprehensive unit tests verifying all `ISS-005` fixes.
- **Verification:** `pytest -v` -> **`35 passed in 25.56s`** (`0` failures, `0` skipped).

---

## 2026-12-20 — Phase-2 Defects4J Ingestion, SZZ Tracer, `EXP-R-001` & `EXP-P-001` (`T-008b`)

- **Implemented Files:**
  - `benchmark/defects4j/szz_and_analyzer.py` & `scripts/build_defects4j_benchmarks.py`: Fixed-commit SZZ tracer (`git blame --porcelain` matching 40-char SHAs over `minimized_patch`), uniform project-window clean commit sampler (excluding Colab synthetic `D4J_*` commits), and `blob_sha`-cached pre-fix (`bug_sha`) `repository_analyzer` AST/graph builder generating `szz_commits.parquet` (`1,231` rows) and `prioritization_candidates.parquet` (`10,567` rows across `158` bugs).
  - `benchmark/tests/test_szz_and_analyzer.py`: 2 unit tests covering patch hunk target lines and end-to-end temp-repo SZZ + candidate extraction.
  - `ml/test_ranking/ranker.py`: Added `dampened_joint` (`(R * I * Q) / (1 + log1p(D))`) strategy to avoid raw `1/D` millisecond amplification.
  - `experiments/configurations/{exp_r_001.yaml, exp_p_001.yaml}`, `scripts/{run_exp_r_001.py, run_exp_p_001.py}`, `experiments/results/{exp_r_001_results.json, exp_p_001_results.json}`: Verified reproducible experiment runners for Change-Risk (`EXP-R-001`), real prioritisation (`EXP-P-REAL`), and leak-free past-only simulated flakiness ablations (`EXP-P-SIM`).
- **Verification:**
  - `pytest -v` (after final code edit): **`33 passed in 24.71s`**.
  - `run_exp_r_001.py` & `run_exp_p_001.py`: Completed cleanly (`exit 0`), saving verified JSON artifacts and documented in `EXPERIMENT_LOG.md` & `EVALUATION_RESULTS.md`.

---

## 2026-12-20 — `benchmark/evaluation/`, `ml/change_risk/` & `ml/test_ranking/`

- **Implemented Files:**
  - `benchmark/evaluation/ranking_metrics.py`: `apfd`, `apfd_c` (cost-cognizant), `recall_at_budget` (10%/25%/50%), `time_to_first_fault`, `ndcg_at_k`, and `wasted_flaky_failures_before_first_fault`.
  - `benchmark/evaluation/flakiness_simulator.py`: Controlled semi-synthetic flakiness injector (`is_simulated=True`) preserving true faults and sampling empirical rates.
  - `ml/change_risk/features.py` & `pipeline.py`: Leak-free diff & strict past-only history features (`t < committed_ts` across timestamp groups) + chronological (`max_tr < min_te`) and cross-project `GroupKFold` risk pipelines (`churn_heuristic`, `logistic_regression`, `random_forest`, `hist_gbdt`).
  - `ml/test_ranking/ranker.py`: Uniform prioritization baselines & ablations (`random`, `cost_only`, `history_only`, `relevance_only`, `coverage_only`, `risk_relevance_cost`, `reliability_relevance_cost`, `conceptual_heuristic`, `cost_unaware_joint`, `weighted_power`) plus `LearnedTestRanker`.
  - Added 8 unit tests across `benchmark/tests/test_ranking_metrics_and_simulator.py`, `ml/tests/test_change_risk.py`, and `ml/tests/test_test_ranking.py`.

---

## 2026-12-20 — `benchmark/defects4j/` Metadata Loader & Phase-2 Colab Extractor (`T-008b` Stage 1)

- **Implemented Files:**
  - `benchmark/defects4j/loader.py`: Strict `data_dir` / `DATA_DIR` loader parsing all `17` Defects4J metadata CSVs (`854` bugs, chronological UTC timestamp sorting, semicolon-split `modified_classes_list`) plus `pilot_summary.parquet`.
  - `benchmark/tests/test_defects4j_loader.py`: Unit tests verifying chronological ordering and schema/file validation errors.
  - `benchmark/colab/defects4j_trace_extractor.ipynb`: Phase-2 Colab extractor for `Csv`, `Codec`, `Time`, `Cli`, `Lang` (exports `tests.relevant`/`tests.trigger`, minimized `.src.patch`, `{fix_sha}~1..{fix_sha}` diff, pre-fix trigger existence check, historical commit pool from `min(bug.id)`, and JUnit per-class durations via `D4J_DEBUG=1`).

---

## 2026-12-20 — `ml/common/`, `benchmark/flakeflagger/`, `ml/test_reliability/` & `EXP-Q-001` (`T-008a`)

- **Implemented Files:**
  - `ml/common/metrics.py`: Fixed-width reliability bins, ECE, Brier score, PR-AUC, ROC-AUC, and OOF F1 threshold tuning.
  - `benchmark/flakeflagger/loader.py`: Strict `data_dir` / `DATA_DIR` FlakeFlagger loader (`processed_data.csv`, `22,236` tests, `24` projects, `811` flaky tests) with 1:1 `test_results.csv` join (`empirical_pass_rate`), supporting `full` (23 features), `static` (11), and `static_plus_churn` (19).
  - `ml/test_reliability/pipeline.py`: Leak-free 5-fold `GroupKFold` trainer & Platt/Isotonic calibrator (`ReliabilityModelBundle` returning `Q(t) = 1 - P(flaky)`), using median imputation + missingness indicators inside pipeline and lightweight 1D OOF inner calibration for threshold selection.
  - `experiments/configurations/exp_q_001.yaml`, `scripts/run_exp_q_001.py`, `experiments/results/exp_q_001_results.json`: Reproducible `EXP-Q-001` benchmark runner & results.
  - `benchmark/colab/defects4j_pilot_colab.ipynb`: Fixed Java 11 `PATH` ordering (`update-alternatives` + `/usr/lib/jvm/java-11-openjdk-amd64/bin` prepended) after live Colab test feedback.
- **Verification:**
  - `pytest -v`: **`21 passed in 23.95s`**.
  - `run_exp_q_001.py`: 18 configurations completed (`FoldMean PR-AUC` up to `0.1430` vs. `0.0405` dummy; `Brier` improved to `0.0383`, `ECE` `0.0356`).

---

## 2026-12-18 — Component 1: `repository_analyzer/` (`T-007`)

- Implemented `models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, and 11 unit/integration tests (`13 passed in 4.75s`, `b7d6355`).

---

## 2026-12-18 — Initial Project Scaffold

- Project root setup, Git initialization, root configuration templates, and `docs/` project memory system.
