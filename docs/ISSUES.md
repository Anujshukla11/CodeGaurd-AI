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
- **Affected Module:** `scripts/run_exp_p_002.py`, `ml/test_ranking/ranker.py`
- **Status:** **RESOLVED (`2026-12-23`, `T-018`)**
- **Resolution:** Rebuilt `prioritization_candidates_v2.parquet` using `T-016` non-clique graph (`non_trigger` noise dropped `62.4% → 55.2%`), removed future `minimized_patch` `R(c)` input (neutral `risk_r=1.0`), accurately renamed/documented `PointwiseTestRanker` (NOT LambdaMART), added `feature_columns` restriction & `cost_mode` (`none`/`raw`/`dampened`), and split `EXP-P-002` strictly into matched `static_only` and `static_plus_coverage` tables with Holm-adjusted paired Wilcoxon & bootstrap CIs. Preserved `EXP-P-001` intact.
- **Verification Status:** **VERIFIED** (`40 passed in 19.71s`, `exp_p_002_results.json`).

### ISS-004: Optimistic Bias in `[SIMULATED JOINT]` Flakiness Simulator (`EXP-P-SIM`)
- **Severity:** High
- **Priority:** P1
- **Affected Module:** `benchmark/evaluation/flakiness_simulator.py`, `scripts/run_exp_p_002.py`
- **Status:** **RESOLVED (`2026-12-23`, `T-018`)**
- **Resolution:** Removed default exclusion of fault-detecting tests (`allow_flaky_fault_tests=True` default), added `S0` (clean-separation legacy upper bound), `S1` (`uniform_overlap` `2%/5%/10%`), and `S2` (`adversarial_fault_flaky`, `25%` fault tests flaky), added `history_mixed_signal` alongside `history_flaky_noise_only`, documented observed FlakeFlagger rates vs assumed parameters, and logged exact flaky-fault subset delay penalties. Preserved `EXP-P-001` intact.
- **Verification Status:** **VERIFIED** (`40 passed in 19.71s`, `exp_p_002_results.json`).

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

