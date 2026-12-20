# Next Steps

## Exact Ordered Queue (Milestone `M3`)

1. **`T-017` (`RESEARCH-CRITICAL`, P0) — Fix `ISS-001` & `ISS-002`, Run `EXP-R-002`:**
   - Remove `50k` diff truncation by extracting exact line/file counts via `git diff --numstat`, exclude empty commits, filter blank/comment lines in `extract_blame_target_lines` + pass `git blame -w -M -C`, and fix `prior_buggy_file_commits` verification-latency leakage (`fixed_ts < committed_ts`).
   - Run `EXP-R-002` with **per-project** and pooled chronological splits + cross-project `GroupKFold`, keeping `EXP-R-001` preserved intact.
2. **`T-018` (`RESEARCH-CRITICAL`, P0) — Fix `ISS-003` & `ISS-004`, Run `EXP-P-002` & `EXP-P-SIM-002`:**
   - Separate `static_only` vs `static_plus_coverage` tables for *all* heuristic and learned rankers using upgraded `T-016` non-clique graph features; add adversarial overlapping flaky fault tests, paired Wilcoxon tests, bootstrap CIs, and effect sizes.
3. **`T-020` (`CORE-FOUNDATION`, P0) — Build `architecture_intelligence/`:**
   - Now unblocked by `T-016`! Add separated structural/contract/test/`co_change` layers, `Ca`/`Ce`/Instability/centrality metrics, typed propagation paths, and 3 distinct risks (`Component`, `Change`, `Propagation`).
4. **`T-019` (`RESEARCH-CRITICAL`, P1) — `Q(t)` sequential CI updater + `docs/ML_METHODOLOGY.md`.**

### Verification Requirements
- Test each increment independently (`pytest -v`) and log all new runs alongside preserved preliminary results.
