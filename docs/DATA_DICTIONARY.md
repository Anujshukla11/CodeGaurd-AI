# Data Dictionary

> **Status:** Populated with verified **FlakeFlagger (`processed_data.csv`, ICSE 2021)** schema (`2026-12-20`). Defects4J commit/test features will be added once Colab extraction completes (`T-008b`).

---

## FlakeFlagger Dataset (`processed_data.csv` & `test_results.csv`)

- **Rows:** `22,236` tests across `24` Java projects (`811` flaky tests, `3.65%` positive rate).
- **Source:** `AlshammariA/FlakeFlagger` (`flakiness-predicter/result/processed_data.csv`) aligned 1:1 with Zenodo `4450723/test_results.csv`.

| Feature / Field | Type | Meaning | Source | Missing Handling | Available at Prediction Time? | Leakage Risk |
|---|---|---|---|---|---|---|
| `test_name`, `testClassName`, `testMethodName` | `str` | Test identifier & class/method names | `processed_data.csv` | Drop from model features (`ID_COLUMNS`) | Yes (metadata) | Identifier memorization if not excluded |
| `project` | `str` | Source Java repository slug | `processed_data.csv` | Required grouping key (`GroupKFold`) | Yes | High leakage if same project spans train & test |
| `flaky` (Target) | `int` `{0, 1}` | Binary flakiness label across 10,000 reruns | `processed_data.csv` | None (`0` nulls) | No (Target label) | N/A |
| `NumPassingRuns`, `NumFailingRuns`, `empirical_pass_rate` | `int` / `float` | 10,000-run observed pass/fail counts & ratio | `test_results.csv` | Analysis only (excluded from `X`) | No (Post-10k rerun outcome) | **Critical Leakage** if used as model input |
| `assertion-roulette`, `conditional-test-logic`, `eager-test`, `fire-and-forget`, `indirect-testing`, `mystery-guest`, `resource-optimism`, `test-run-war` | `int` | Static test-smell indicators / counts per test | `processed_data.csv` | Median imputer + indicator | **Yes** (static AST) | Low (project-held-out `GroupKFold` enforced) |
| `testLength`, `numAsserts` | `float` / `int` | Test method LOC & assertion count | `processed_data.csv` | `273` nulls imputed via training-fold median + indicator | **Yes** (static AST) | Low |
| `num_third_party_libs` | `int` | Number of third-party libraries referenced by test | `processed_data.csv` | Median imputer + indicator | **Yes** (static AST) | Low |
| `numCoveredLines`, `projectSourceLinesCovered`, `projectSourceClassesCovered` | `float` / `int` | Dynamic code coverage footprint of the test | `processed_data.csv` | `273` nulls on `numCoveredLines` via fold median | Only when coverage (`JaCoCo`) or prior run coverage exists | Low (snapshot-level; compare in `static` vs `full` ablation) |
| `ExecutionTime` | `float` | Measured test execution runtime (seconds) | `processed_data.csv` | Fold median imputer + indicator | Only from prior CI run history (`Surefire`) | Moderate if unseen test has no prior CI timing |
| `hIndexModificationsPerCoveredLine_window{5,10,25,50,75,100,500,10000}` | `float` | Historical change frequency over lines covered by the test within commit windows | `processed_data.csv` | Fold median imputer + indicator | Pre-run if computed strictly at `t < commit_time` | **Snapshot caveat:** Fixed at repo checkout SHA; enforce `GroupKFold` by `project` |
