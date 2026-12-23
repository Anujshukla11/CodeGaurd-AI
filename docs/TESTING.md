# Testing Strategy & Verification Log

> **Status:** All M2 core suites active across `tests/`, `repository_analyzer/`, `ml/`, and `benchmark/`.

## Testing Layers

1. **Smoke & Environment Tests (`tests/`):** Verifies M1–M2 imports and `tree-sitter-java` baseline (`2` tests).
2. **Repository Analyzer Tests (`repository_analyzer/tests/`):** Verifies diff parsing (`4`), AST/complexity/JUnit/fields/overloads/`@Override` (`5`), `NetworkX` typed contract edges/provenance/no-wildcard-clique, `this.<field>`/`<field>`/`super` receiver mapping without false collisions, Surefire/JaCoCo XML, and multi-commit Git analysis (`5`).
3. **Architecture Intelligence Tests (`architecture_intelligence/tests/`):** Verifies layered graphs, overload-ambiguity downgrade, prod-only package graph, configurable `max_hops` (`1..4`) with provenance paths, prod-only `Ca`/`Ce`/Instability/`call_cohesion_proxy`, separated temporal-cutoff `co_change_graph` (`< cutoff_ts`), and 3 distinct risk dataclasses (`4`).
4. **ML Tests (`ml/tests/`):** Verifies ECE/Brier/PR-AUC + paired Wilcoxon/bootstrap/Holm stats (`4`), `GroupKFold` reliability & calibration (`3`), sequential Beta-Binomial `Q(t)`, Welford runtime stats, `adaptive_ece`/`brier_skill_score`/`safe_log_loss`, and `temperature` scaling (`2`), diff/chronological/per-project/bootstrap change-risk & verification-latency leakage guards (`4`), ranking heuristics/`PointwiseTestRanker` feature subsetting & cost modes (`3`), two-stage provenance tiering, non-discard fallback, tiered coverage fusion, and diversity Stage-2 (`2`), and **`T-023` oracle-leakage invariance, `P0` vs `P1`, `P2` non-sole/unknown/burst, `P3` `k=1/k=2` capped/uncapped, multi-canary/duplicate-skip/reversed-order/ambiguous/budget-blocked/cost-attribution, `S6`/`S7` chronological decay, separate `P4`/`P5` LOPO, `P5` end-to-end, all 4 explanation classes, determinism, YAML consumption, gate, overwrite protection, and metadata (`10`)**.
5. **Benchmark & Evaluation Tests (`benchmark/tests/`):** Verifies FlakeFlagger loader (`2`), Defects4J metadata loader (`2`), prioritization/budget metrics + overlapping/adversarial flakiness simulator (`4`), and SZZ v1/v2 blame filtering, `--numstat`, and pre-fix AST candidate extraction (`3`).

## Verified Test Command

```powershell
& "$env:LOCALAPPDATA\codeguard-ai\venv\Scripts\python.exe" -m pytest -v
```

## Latest Verified Test Results

- **Date:** 2026-12-23 (after `T-023` audit remediation; full `EXP-F-001` NOT launched)
- **Environment:** `C:\Users\Jayendra\AppData\Local\codeguard-ai\venv` (Python `3.10.5`, `pytest 9.2.0`)
- **Result:** **`59 passed in 14.75s`** (0 failures, 0 skipped across all 5 test packages).
