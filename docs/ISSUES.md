# Issue Register

Audited directly against source code, datasets, and JSON outputs on `2026-12-21`.

### ISS-001: SZZ Label Noise, Diff Truncation & 12.9x Size Confound (`EXP-R-001`)
- **Severity:** High
- **Priority:** P0
- **Affected Module:** `benchmark/defects4j/szz_and_analyzer.py`, `scripts/build_defects4j_benchmarks.py`
- **Status:** OPEN
- **Description:** Direct audit of `szz_commits.parquet` (`1,231` rows) found classic B-SZZ flaws: `extract_blame_target_lines` blames comments/blank lines/formatting and arbitrary pure-insertion anchor lines without `-w -M -C`. `diff_unified` is truncated at `50,000` chars (`45/221` = `20.4%` of buggy commits truncated vs `24/1,010` = `2.4%` clean), `40` clean commits (`0` buggy) have empty diffs, and median diff size is `12,262` chars (buggy) vs `950` chars (clean) — a `12.9x` size confound explaining why `churn_heuristic` alone reaches cross-project `ROC-AUC = 0.8765`. Global chronological `70/30` split also shifts project mix (`Lang`: `426` train -> `39` test; `Csv`: `30` train -> `147` test) and positive rate (`21.3%` -> `10.3%`).
- **Expected Behaviour:** Unbiased diff features (via `--numstat` without truncation), filtered whitespace/comment/refactoring hunks, empty commits excluded, and per-project chronological splits reported alongside pooled splits.
- **Actual Behaviour:** Size-confounded B-SZZ labels and hardcoded `~1:4` clean subsampling (`17.95%` positive rate).
- **Proposed Resolution:** Refactor SZZ/feature extraction in `M3` (`T-009`), document label noise, and re-run `EXP-R-002`.
- **Verification Status:** PENDING

### ISS-002: Verification-Latency Temporal Leakage in `prior_buggy_file_commits`
- **Severity:** High
- **Priority:** P0
- **Affected Module:** `ml/change_risk/features.py`
- **Status:** OPEN
- **Description:** `build_commit_feature_table` enforces `committed_ts < ts_val`, but increments `file_buggy_counts` whenever `is_buggy == 1`. In reality, whether a commit introduced a bug is unknown until the bug is later fixed (`t_fix > ts_val`), leaking future bug-discovery information into earlier commits.
- **Expected Behaviour:** Past defect counts at `ts_val` only include defects whose `fixed_timestamp < ts_val`.
- **Actual Behaviour:** Uses `is_buggy_commit` immediately after `committed_ts`.
- **Proposed Resolution:** Pass `fixed_timestamp` (label availability time) into history feature updates or exclude `prior_buggy_file_commits` when unavailable.
- **Verification Status:** PENDING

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

