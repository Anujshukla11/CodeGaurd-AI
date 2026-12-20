# Issue Register

Audited directly against source code, datasets, and JSON outputs on `2026-12-21`.

### ISS-001: SZZ Label Noise, Diff Truncation & Size Confound (`EXP-R-001` → `EXP-R-002`)
- **Severity:** High
- **Priority:** P0
- **Affected Module:** `benchmark/defects4j/szz_and_analyzer.py`, `scripts/build_szz_v2_and_audit.py`
- **Status:** **MITIGATED (Label Noise Documented, `2026-12-21`, `T-017`)**
- **Description:** Direct audit of `szz_commits.parquet` (v1) found `50k` char truncation (`45/221` buggy diffs), `40` empty clean diffs, un-filtered comments/blanks/pure-insertions, missing `-w -M -C`, and a `12.9x` size confound.
- **Resolution & Honest Residual Risk:** Built `szz_commits_v2.parquet` (preserving v1 intact) with exact untruncated `--numstat`, streaming hunk counts, `-w -M -C`, `is_meaningful_code_line` filtering, pure-insertion skipping, and `37` empty clean diffs removed (`45` dropped, `23` added, `176` kept; `Csv 1166ca605bcc` formatting commit cleanly dropped). **However**, audit confirmed residual B/AG-SZZ limits: `19.2x` median churn confound persists (`230` vs `12`), bulk commits (`>=20` files or `>=1000` churn) are `23.6%` buggy vs `3.5%` clean, `11/158` bugs lose all v2 targets, and `Csv 086f434320e6` (whitespace/escaping fix) is a real false-negative trade-off. Documented honestly in `EXP-R-002` (both `all_commits` and `no_bulk_commits`).
- **Verification Status:** **VERIFIED** (`37 passed`, `szz_v1_vs_v2_audit.json`, `exp_r_002_results.json`).

### ISS-002: Verification-Latency Temporal Leakage in `prior_buggy_file_commits`
- **Severity:** High
- **Priority:** P0
- **Affected Module:** `ml/change_risk/features.py`
- **Status:** **RESOLVED (`2026-12-21`, `T-017`)**
- **Description:** `build_commit_feature_table` incremented `file_buggy_counts` immediately after `committed_ts`, leaking future bug-fix discovery into earlier commits.
- **Resolution:** Added mandatory `label_available_ts_col` verification-latency guard (`ValueError` if omitted with `include_buggy_history=True`). Buggy-file counts now activate strictly when `earliest_fixed_ts < current_ts` (same-second ties blocked). Added `include_buggy_history=False` option and full-repo past-only commit counts (`repo_prior_*`).
- **Verification Status:** **VERIFIED** (regression tests in `ml/tests/test_change_risk.py`; `37 passed in 26.41s`).

### ISS-003: Non-Apples-to-Apples Feature Comparison & Fix-Patch Risk Input in `EXP-P-001`
- **Severity:** High
- **Priority:** P0
- **Affected Module:** `scripts/run_exp_p_001.py`, `ml/test_ranking/ranker.py`
- **Status:** OPEN
- **Description:** (1) `learned_hist_gbdt` receives both `static_relevance` and `is_d4j_relevant` (Defects4J dynamic classloader coverage proxy, `100.0%` hit on pre-existing triggers vs `27.3%` non-triggers), whereas `dampened_joint` and `relevance_only` see static AST only (`97.0%` trigger hit vs `62.4%` non-triggers). (2) `LearnedTestRanker` is a pointwise binary classifier (not pairwise LambdaMART), feeds raw `joint_heuristic_score = (R*I*Q)/d`, and divides probabilities by raw `d` when `cost_normalize=True`. (3) `_compute_bug_risk_scores` evaluates `R(c)` on `minimized_patch` (the future fix) rather than the pre-fix/introducing change.
- **Expected Behaviour:** Separate static-only vs. coverage-enriched ablations for *every* model (including learned rankers), and avoid scoring the fix diff as the risky change.
- **Actual Behaviour:** Mixed feature sets between heuristic and learned tracks in `EXP-P-001`.
- **Proposed Resolution:** Split `EXP-P-002` cleanly into `static_only` and `static_plus_coverage` grids, test dampened cost normalization, and run Wilcoxon + bootstrap CIs.
- **Verification Status:** PENDING

### ISS-004: Optimistic Bias in `[SIMULATED JOINT]` Flakiness Simulator (`EXP-P-SIM`)
- **Severity:** High
- **Priority:** P1
- **Affected Module:** `benchmark/evaluation/flakiness_simulator.py`, `scripts/run_exp_p_001.py`
- **Status:** OPEN
- **Description:** `simulate_flaky_suite_outcomes` explicitly excludes `true_fault_tests` from ever being flaky (`eligible = [t for t in test_names if t not in true_fault_tests]`), guaranteeing `Q_hat(t)` never demotes a true regression test. Furthermore, `history_only` receives `past_fails / 20` composed purely of flaky noise (no historical fault catches), making it weaker than `random` on `WastedFlaky` (`0.660` vs `0.315`).
- **Expected Behaviour:** Sensitivity experiments should also evaluate an adversarial regime where a fraction of true fault-exposing tests are flaky, and avoid labeling the `63%–82%` reduction as anything stronger than a clean-separation simulated upper bound.
- **Actual Behaviour:** Reported `[SIMULATED JOINT]` results reflect ideal separation between flaky tests and fault-exposing tests.
- **Proposed Resolution:** Add adversarial overlapping-flaky mode + historical fault-detection signal for `history_only` in `EXP-P-SIM-002`.
- **Verification Status:** PENDING

### ISS-005: `repository_analyzer` AST & Dependency-Graph Precision Gaps
- **Severity:** Medium
- **Priority:** P1
- **Affected Module:** `repository_analyzer/models.py`, `repository_analyzer/ast_parser.py`, `repository_analyzer/dependency_graph.py`
- **Status:** **RESOLVED (`2026-12-21`, `T-016`)**
- **Description:** Direct code inspection found: (1) `imports_pkg` wildcard edges created dense package cliques, contributing to `static_relevance > 0` firing on `62.4%` of non-trigger tests in `prioritization_candidates.parquet`; (2) field types, method parameters, return types, and `throws` clauses were not extracted; (3) overloaded Java methods collided on `qualified_name`; (4) no `overrides` edges or `verified` vs `inferred` edge provenance tags.
- **Resolution:** Added `parameter_types`, `return_type`, `thrown_types`, `is_override`, `signature` / `signature_key`, and `field_types` to canonical models & AST parser; switched `map_diff_to_methods` deduplication to `signature_key`; added `field_type`, `param_type`, `return_type`, `throws_type`, `overrides`, and `provenance`/`provenances` (`syntax_direct`, `inferred_heuristic`, `package_wildcard`); defaulted `build_dependency_graph(include_wildcard_imports=False)` and ignored wildcard-only edges in `compute_impact_distances`; suppressed self-method unqualified call false positives. *(Note: separated Git `co_change` edges belong to `architecture_intelligence/` `T-020`.)*
- **Verification Status:** **VERIFIED** (`35 passed in 25.56s`, including `test_parse_fields_signatures_overloads_throws_and_override` and `test_typed_contract_edges_override_provenance_and_no_wildcard_clique`).

### ISS-006: Missing `AGENTS.md`, Stale Doc Claims, EOL Diffs & Tight `C:` Disk (`4.57 GB`)
- **Severity:** Low
- **Priority:** P2
- **Affected Module:** Root / `docs/`
- **Status:** **PARTIALLY RESOLVED (`2026-12-21`, `D-009`)**
- **Description:** `AGENTS.md` created at repo root; stale status reconciled across `README.md`, `ROADMAP.md`, `SYSTEM_ARCHITECTURE.md`, `MILESTONES.md`, `TASKS.md`, `EVALUATION_RESULTS.md`, `EXPERIMENT_LOG.md`, `RISKS.md`. Remaining monitored operational items: `C:` free space (`4.57 GB`), `36` EOL/blank-line-only `M` diffs, and absent `python -m pip` in external venv.
- **Verification Status:** `AGENTS.md` & doc updates verified; EOL diffs remain untouched to avoid noisy formatting commits.

## Template for New Issues

```markdown
### ISS-XXX: <Short Title>
- **Severity:** Critical | High | Medium | Low
- **Priority:** P0 | P1 | P2
- **Affected Module:** <module>
- **Status:** OPEN | INVESTIGATING | RESOLVED
- **Description:** ...
- **Steps to Reproduce:** ...
- **Expected Behaviour:** ...
- **Actual Behaviour:** ...
- **Proposed Resolution:** ...
- **Verification Status:** PENDING | VERIFIED
```

