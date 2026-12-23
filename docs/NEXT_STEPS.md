# Next Steps

## `T-020` Completed (`D-010 Option 2` Approved) — Paused For Next-Phase Review

1. **Primary Next Step — `T-021` (`EXP-P-003` & `EXP-R-003`):**
   - Run hop-limit sweep (`max_hops=1, 2, 3, 4`) reporting trigger recall, non-trigger noise, and candidate-set size.
   - Evaluate Stage-1 provenance-aware selection + Stage-2 diversity-aware selection vs flat baselines (`relevance_only`, `dampened_joint`, `pointwise_hist_gbdt`) under equal execution budgets.
   - Test tiered/secondary coverage fusion across all 5 projects (preserving the negative `Cli` case).
   - Always report 5-project macro averages, `Lang` vs non-`Lang`, and random-tie vs duration-tie sensitivity.
   - Evaluate architectural metrics (`Ca`, `Ce`, Instability, centrality, `call_cohesion_proxy`) inside `R(c)` (`EXP-R-003`, `RQ5`).
2. **Parallel / Follow-On Research Tasks:**
   - **`T-019` (`EXP-Q-002` + `docs/ML_METHODOLOGY.md`)**: cold-start + sequential Beta-Binomial live CI updater.
   - **`T-023` (`EXP-F-001`, `H4`)**: non-punitive flaky-candidate flagging + selective rerun triage vs punitive `I*Q` demotion.
3. **Optional Time-Boxed Investigation — `T-033` (`EXP-CI-001`, Colab-Only):**
   - Inspect `RTPTorrent` (`CC-BY-4.0`, `~5.0 GB` zip on Zenodo — do **not** download locally with `4.57 GB` free on `C:`) on 3–5 Java repos for feasibility; stop cleanly if inadequate.
4. **Deferred Until After `T-021` Review:** `T-022` (`change_planner/`), `T-024` (`backend/`), `T-025` (`frontend/`), `T-026` (`github_action/`).
