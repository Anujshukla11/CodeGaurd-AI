# Next Steps

## `T-021` Completed Locally (NOT Pushed) — Paused For Evidence Review

1. **Review `T-021` Results ([EVALUATION_RESULTS.md](EVALUATION_RESULTS.md), [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md)):**
   - Decide whether to push local `T-021` commits to `origin/main`.
   - Note the empirical lessons before locking ranking defaults: `syntax_h2` cuts non-trigger noise (`55.2% → 23.4%` at `93.4%` recall), `tiered_cov_after_mirror` fixes the `max`-fusion `APFDc` drop (`p_holm=6.0e-5`), **but** `method-name overlap` (`flat_dampened_v21`) still leads `R@10%` on `Cli` (`0.343 vs 0.197`) because of `237` fan-in non-triggers at `dist=1`; `diverse_stage1_pool` trades `APFDc` for `CompCov@10%`; and `EXP-R-003` shows `A4-F2` CIs all cross 0 (centrality+complexity+cohesion help vs `F0`, raw `Ca/Ce` hurt cross-project).
2. **Recommended Next Research Steps (Pending Approval):**
   - **`T-019` (`EXP-Q-002` + `docs/ML_METHODOLOGY.md`)**: cold-start + sequential Beta-Binomial CI updater.
   - **`T-023` (`EXP-F-001`, `H4`)**: non-punitive flaky-candidate flagging + selective rerun triage vs blind `I*Q` demotion.
   - **Optional Colab `T-033` (`EXP-CI-001`):** time-boxed `RTPTorrent` feasibility check (Colab-only).
   - **Product track after research review:** `T-022` (`change_planner/`), using `syntax_direct` provenance & `diverse_within_tier` safely without overclaiming `R(c)` arch lift.
