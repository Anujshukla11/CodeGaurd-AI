# Next Steps

## Paused For `T-017` Review (Do Not Start `T-018` / `T-020` Until Approved)

1. **Review `T-017` Findings:** Check `szz_v1_vs_v2_audit.json` (residual `19.2x` size confound, `45` dropped / `23` added, `Csv 086f434320e6` false-negative trade-off), 3-protocol `EXP-R-002` trade-offs (`4/5` per-project chronological splits are low power with `1–3` test positives; `CP-FoldPR=0.7267` all / `0.6670` `no_bulk` at `17.6%` sampled rate vs `0.90%–1.80%` natural rate), and confirm final `R(c)` evaluation protocol preference.
2. **Next Approved Task — `T-018` (`RESEARCH-CRITICAL`, P0):**
   - Fix `ISS-003` (`static_only` vs `static_plus_coverage` apples-to-apples grid, dampened cost norm, no fix-patch `R(c)` input) & `ISS-004` (adversarial overlapping flaky fault tests + historical fault catches for `history_only`).
   - Run `EXP-P-002` & `EXP-P-SIM-002` with paired Wilcoxon signed-rank tests + bootstrap CIs while keeping `EXP-P-001` intact.
3. **After `T-018` — `T-020` (`architecture_intelligence/` foundation, unblocked by `T-016`).**
