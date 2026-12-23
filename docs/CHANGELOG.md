# Changelog

All notable changes to architecture, APIs, models, dependencies, data processing, or documentation will be recorded here.

## [Unreleased] — 2026-12-18

### Added
- Initial `codeguard-ai` repository scaffold and Git initialization on `main` (`8d914ec`).
- Root configuration templates, `LICENSE` (MIT), and core documentation suite.
- Literature review (`docs/RESEARCH_BACKGROUND.md`) and dataset inspection (`docs/DATASETS.md`).
- Experimental protocol (`docs/EXPERIMENTS.md`) covering temporal/project-held-out splits, budgets, ablations, and `[SIMULATED JOINT]` rules.
- Google Colab Defects4J `v3.0.1` pilot notebook (`benchmark/colab/defects4j_pilot_colab.ipynb`) and bridge guide (`benchmark/colab/README.md`).
- Environment smoke tests (`tests/test_environment_smoke.py`).
- Component 1 (`repository_analyzer/`): `models.py`, `git_diff.py`, `ast_parser.py`, `dependency_graph.py`, `test_mapper.py`, and 11 unit/integration tests (`T-007`).
- Shared ML calibration metrics (`ml/common/metrics.py`), FlakeFlagger dataset loader (`benchmark/flakeflagger/loader.py`), leak-free `GroupKFold` reliability pipeline (`ml/test_reliability/pipeline.py`), `EXP-Q-001` config/runner/results, and `DATA_DICTIONARY.md` (`T-008a`).
- Fixed Java 11 `PATH` ordering in `benchmark/colab/defects4j_pilot_colab.ipynb`.
- Defects4J metadata loader (`benchmark/defects4j/loader.py`), unit tests, and Phase-2 Colab trace/duration extractor (`benchmark/colab/defects4j_trace_extractor.ipynb`).
- Prioritisation & budget evaluation suite (`benchmark/evaluation/`), leak-free Change-Risk features & pipelines (`ml/change_risk/`), and cost-sensitive reliability-aware test ranker (`ml/test_ranking/`).
- SZZ blame tracer and pre-fix AST prioritization builder (`benchmark/defects4j/szz_and_analyzer.py`, `scripts/build_defects4j_benchmarks.py`, 2 tests).
- Cost-dampened prioritisation strategy `dampened_joint` (`(R * I * Q) / (1 + log1p(D))`) in `ml/test_ranking/ranker.py`.
- Reproducible `EXP-R-001` & `EXP-P-001` configs, runners, verified JSON result artifacts, and `docs/EVALUATION_RESULTS.md`.
- Root `AGENTS.md` governance contract (`D-009`), approved Decisions `D-005`–`D-009`, secondary `RQ5`, and concrete `T-016`–`T-032` task plan.
- `repository_analyzer/` v2 (`T-016`, `ISS-005`): field/param/return/`throws` extraction, `@Override`, overload-safe `signature_key`, edge provenance (`syntax_direct`, `inferred_heuristic`, `package_wildcard`), and wildcard clique exclusion.
- SZZ v2 & verification-latency fix (`T-017`, `ISS-001`, `ISS-002`): `is_meaningful_code_line`, `parse_numstat_output`, `-w -M -C`, mandatory `label_available_ts_col` guard, `evaluate_per_project_chronological`, `bootstrap_pr_auc_delta_ci`, `szz_v1_vs_v2_audit.json`, and `EXP-R-002` (`EXP-R-001` preserved intact).
- Fair prioritisation, adversarial flakiness simulation & paired stats (`T-018`, `ISS-003`, `ISS-004`): `ml/common/stats.py`, `PointwiseTestRanker`, overlapping/adversarial `flakiness_simulator.py`, `exp_r_002_fold_audit.json`, `prioritization_candidates_v2.parquet`, and `EXP-P-002` / `EXP-P-SIM-002` (`EXP-P-001` preserved intact).
- Research reassessment report (`docs/RESEARCH_REASSESSMENT.md`, `T-018.1`) and approved Decision `D-010` Option 2 (with qualifications).
- `repository_analyzer/` v2.1 (`T-020`): `field_type_map`, `this.<field>.m()`, bare `<field>.m()`, `super.m()`, and two-pass call resolution preventing false heuristic collisions.
- `architecture_intelligence/` v1 (`T-020`, `D-005`, `D-010`): layered `ArchitectureGraph` (`class_graph`, overload-safe `method_call_graph`, `package_graph`, `test_to_prod_edges`, separate `< cutoff_ts` `co_change_graph`), prod-only `ComponentMetrics` (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`, `call_cohesion_proxy`), configurable-hop `analyze_change_impact` (default `max_hops=2`), and 3 strictly distinct risk dataclasses (`ComponentRisk`, `ChangeRisk`, `PropagationRisk`).
- `T-021` (`EXP-P-003` & `EXP-R-003`): `ml/test_ranking/two_stage.py` (+ 2 unit tests), `scripts/{build_t021_arch_datasets.py, run_exp_p_003.py, run_exp_r_003.py}`, `experiments/configurations/{exp_p_003.yaml, exp_r_003.yaml}`, and verified result JSONs (`exp_p_003_results.json`, `exp_r_003_results.json`); all prior artifacts preserved intact.
- `T-019` (`EXP-Q-002` & `docs/ML_METHODOLOGY.md`): `adaptive_expected_calibration_error`, `brier_skill_score`, `safe_log_loss`, 1-param `temperature` scaling, `ml/test_reliability/sequential.py` (Beta-Binomial updater + Welford online runtime tracker + regression-safe rerun-pair update), `experiments/configurations/exp_q_002.yaml`, `scripts/run_exp_q_002.py`, and `experiments/results/exp_q_002_results.json` (`EXP-Q-001` untouched).
- `T-023` implementation (`EXP-F-001` full run held for approval): `ml/failure_analysis/triage.py`, `ml/explainability/evidence.py`, `benchmark/evaluation/exp_f_001_harness.py`, `experiments/configurations/exp_f_001.yaml`, gated `scripts/run_exp_f_001.py`, adversarial/LOPO/budget tests, amended `docs/EXP_F_001_DESIGN.md`, and revised `docs/REPOSITORY_DATA_ENGINE_PROPOSAL.md` (`D-011`, `D-012`).
- `T-023` audit remediation (`59/59` pytest; full run still held): removed oracle `sole_coverers` leakage (`compute_static_sole_coverers`), chronological `S7` `prior_history`, multi-canary causal probe (`canary_min_probes=2`, explicit cost attribution, estimator update, non-freezing ambiguous/budget-blocked handling), authoritative YAML config (`sensitivity_sweeps`, `uncapped_p3_references`, independent `P5` LOPO, `Lang`/non-`Lang`, `q_latent_cov_by_tier`, per-project triage quality, all-metric seed IQR, 5-family Holm tests, metadata, `--overwrite`, exit-`2` gate), and reconciled `docs/EXP_F_001_DESIGN.md`.
- `T-023` performance & restart-safety patch (`62/62` pytest; full run still held): bit-identical `scipy.special.betaincinv` + `clone()`/`posterior_key()`, isolated `EvalCache`, atomic temp-file + `os.replace` writes, per-scenario checkpointing (`exp_f_001_ckpt_v1`), and strict `--resume` compatibility validation (`10`-bug `S2` profile `174.96s → 2.16s`; full run projected `104.2 hr → ~1.25 hr`).

### Changed
- Reconciled stale docs (`README.md`, `ROADMAP.md`, `SYSTEM_ARCHITECTURE.md`, `MILESTONES.md`, `TASKS.md`, `RISKS.md`, `ISSUES.md`, `PROJECT_STATUS.md`, `HANDOFF.md`) and marked `EXP-R-001` & `EXP-P-001` clearly as historical preliminary baselines (`D-008`).
- Approved and logged `D-001`–`D-004`; resolved `BLK-001`; deferred BugSwarm (`T-004`).
- Pinned core M1–M2 Python dependencies in `pyproject.toml` and `requirements.txt`; verified external `.venv` setup (`SETUP_GUIDE.md`, `REPRODUCIBILITY.md`, `TESTING.md`).
- Updated `run_exp_p_001.py` Track 3B (`[SIMULATED JOINT]`) to estimate `Q_hat(t)` strictly from past 20-build Binomial history with zero future fault leakage and added `learned_hist_gbdt_q_gated`.
- Completed Milestone **M2** (`T-007` & `T-008`, `33/33` tests verified passing).
