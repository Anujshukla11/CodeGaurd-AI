# Next Steps

## Paused For `T-018` Review (Do Not Start `T-020` Until Approved)

1. **Review `T-018` Results:** Inspect `EXP-R-002` held-out fold audit (`exp_r_002_fold_audit.json`), `EXP-P-002` matched `static_only` vs `static_plus_coverage` tables, and `EXP-P-SIM-002` `S0`/`S1`/`S2` sensitivity + Holm-adjusted paired tests in [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md) and [EVALUATION_RESULTS.md](EVALUATION_RESULTS.md).
2. **Next Pending Approval — `T-020` (`CORE-FOUNDATION`, P0):**
   - Build lean `architecture_intelligence/` reusing `repository_analyzer/` v2 (`T-016`): separated structural/contract/test/`co_change` layers, `Ca`/`Ce`/Instability/centrality metrics, typed propagation paths, and 3 distinct risks (`Component`, `Change`, `Propagation`).
3. **Subsequent Queue:** `T-019` (`Q(t)` sequential CI updater + `ML_METHODOLOGY.md`) → `T-021` (`RQ5` architecture ablation) → `T-022` (`change_planner/` + `plan-vs-diff`) → `T-023` (`failure_analysis/` + `explainability/`).
