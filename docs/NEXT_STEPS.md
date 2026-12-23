# Next Steps

## `T-019` Completed Locally (`d8b8fe6` + `T-019` NOT Pushed) — Paused For Calibration Review

1. **Review `T-019` Calibration & Sequential Reliability Findings ([ML_METHODOLOGY.md](ML_METHODOLOGY.md), [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md)):**
   - Decide whether to push `d8b8fe6` (`T-021` doc clarifications) and the local `T-019` commits to `origin/main`.
   - Confirm using `sigmoid` calibration on `RF balanced` (or `isotonic` on `HistGBDT` pre-exec), weak prior **`kappa=5`**, and **one-sided lower confidence bounds** `[q_lo, 1.0]` for boundary coverage.
2. **Next Task After Review — `T-023` (`EXP-F-001`, `H4`):**
   - Non-punitive flaky-candidate flagging + selective rerun policies vs punitive `I*Q` demotion under `S1`/`S2` overlapping flakiness, plus structured explainability.
3. **Held On Approval:** `T-022` (`change_planner/`) and `T-033` (`EXP-CI-001` `RTPTorrent`, Colab-only).
