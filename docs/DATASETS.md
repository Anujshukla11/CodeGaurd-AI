# Candidate Datasets & Compatibility Assessment

> **Status:** Initial source inspection completed (`T-004`, 2026-12-18). No raw datasets have been downloaded onto the local drive. Following Decision `D-003`, incompatible datasets must **never** be merged row-for-row as real joint observations.

---

## Summary Comparison

| Dataset | Primary Focus | License | Scale / Size (Verified) | Execution / Host Requirements | Suitability for CodeGuard AI |
|---|---|---|---|---|---|
| **Defects4J** (`v3.0.1`) | Reproducible Java regressions & bug-fixing commits | **MIT** | 17 Java projects; **854 active bugs** (+10 deprecated) | Linux/macOS/WSL, **Java 11**, Git ≥ 1.9, SVN ≥ 1.8, Perl ≥ 5.0.12, `TZ=America/Los_Angeles` | **Primary (High)** — via Google Colab extraction (`D-001`) |
| **FlakeFlagger** (Zenodo `4450723`) | Flaky test prediction & 10,000-run empirical flake rates | **CC BY 4.0** | 24 Java projects (`Project_Info.csv`), 811 flaky tests (~3.6%); total archive `32.86 GB`, **summary CSVs `9.91 MB`** | Python only for summary CSVs (`test_results.csv`, `test_features.csv`); `.tgz` logs huge & optional | **Primary (High)** — summary CSVs usable directly in Python |
| **IDoFT** (`TestingResearchIllinois/idoft`) | Crowd-sourced flaky tests & categories (`OD`, `ID`, `NIO`, etc.) | **No explicit LICENSE file** in repo root (academic public catalog) | Java Maven `8,075` rows (`pr-data.csv`), Java Gradle `1,029` rows (`gr-data.csv`), Python `1,618` rows (`py-data.csv`) | Lightweight Git/CSV download (`~2.3 MB` Java CSVs) | **Secondary / Auxiliary** — positive-only labels; useful for category validation & project mining, not standalone binary training |
| **BugSwarm** (`BugSwarm/bugswarm`) | Real CI fail-pass build pairs (Travis CI / GitHub Actions) | **BSD 3-Clause** | ~3,091 baseline artifacts (1,827 Java, 1,264 Python) + ongoing updates | **Requires Docker** for container reproduction; `api.bugswarm.org` returned `WinError 10061` (connection refused) on 2026-12-18 | **Deferred** — Docker incompatible with standard Google Colab & current local disk (`5.59 GB`); API unreachability observed |

---

## Detailed Dataset Inspection

### 1. Defects4J (`rjust/defects4j`, Tag `v3.0.1`)
- **Repository:** `https://github.com/rjust/defects4j`
- **License:** MIT License.
- **Data Format & Structure:** CLI infrastructure + `active-bugs.csv` / `deprecated-bugs.csv` per project (`Chart`, `Cli`, `Closure`, `Codec`, `Collections`, `Compress`, `Csv`, `Gson`, `JacksonCore`, `JacksonDatabind`, `JacksonXml`, `Jsoup`, `JxPath`, `Lang`, `Math`, `Mockito`, `Time`), offering buggy (`<id>b`) and fixed (`<id>f`) revisions plus `defects4j export` metadata and triggering tests.
- **Verified Requirements (`v3.0.1` README):** Targets **Java 11** (earlier v2.x used Java 8), Git, Subversion, Perl + `cpanm`, and `TZ=America/Los_Angeles`. Incompatible with the current local Windows setup (JDK 25 only, no SVN/WSL), so extraction will run in **Google Colab** (`D-001`).
- **Known Limitations (Critical for Research Design):**
  1. **Explicitly excludes flaky and broken tests:** By design, Defects4J removes intermittent and always-failing tests, so it cannot supply real flakiness labels on its own.
  2. **Manually minimized bug-fixing commits:** Maintainers pruned unrelated edits, and Defects4J lacks negative (benign/non-buggy) PR commits unless augmented with regular commit history from the underlying repositories.
  3. **Leakage risk:** Triggering tests in `<id>f` are often added or modified in the fixing commit; experiments must strictly separate pre-fix existing tests vs. patch-added tests and respect chronological commit ordering.

### 2. FlakeFlagger (`Zenodo 4450723` / `AlshammariA/FlakeFlagger`)
- **Record & Code:** `https://zenodo.org/records/4450723` and `https://github.com/AlshammariA/FlakeFlagger`
- **License:** CC BY 4.0 (dataset on Zenodo).
- **Verified Archive Composition:** 27 files totaling `32,860.71 MB` (`~32.1 GiB`), where 24 per-project `.tgz` archives (35.9 MB to 7,712.1 MB each) account for >99.9% of the size. The three summary CSV files total only **`9.907 MB`**:
  - `Project_Info.csv` (`0.002 MB`, 24 rows): `URL, SHA`
  - `test_results.csv` (`3.353 MB`): `Project, Test, IsFlaky, NumFailingRuns, NumPassingRuns, FirstFailingRunID, FirstPassingRunID, UniqueFailingExceptionTypes` (10,000 runs per suite)
  - `test_features.csv` (`6.552 MB`): 30 columns covering test identifiers, `flaky`, `flaky_source`, 8 test smells (`assertion-roulette`, `conditional-test-logic`, `eager-test`, `fire-and-forget`, `indirect-testing`, `mystery-guest`, `resource-optimism`, `test-run-war`), `testLength`, `numAsserts`, `numCoveredLines`, `ExecutionTime`, `projectSourceLinesCovered`, `projectSourceClassesCovered`, 8 historical change-frequency windows (`hIndexModificationsPerCoveredLine_window5`..`window10000`), and `num_third_party_libs`.
- **Known Limitations:**
  1. **Severe class imbalance:** ~3.6% positive (`811` flaky tests across 24 projects). Requires PR-AUC, F1, calibration (Brier score / ECE), and threshold sensitivity analysis.
  2. **Snapshot-only history:** Features represent a single pinned `SHA` per project rather than longitudinal CI runs across sequential commits. Cross-validation **must** use **project-held-out (Leave-One-Group-Out / GroupKFold)** splits so tests from the same project do not leak across train and test folds.
  3. **Download discipline:** Only the 3 CSVs (`9.91 MB`) should be downloaded; the `.tgz` archives must remain excluded.

### 3. IDoFT (`TestingResearchIllinois/idoft`)
- **Repository & Portal:** `https://github.com/TestingResearchIllinois/idoft` (`http://mir.cs.illinois.edu/flakytests`)
- **License Status:** **No `LICENSE` file exists** in the GitHub repository root (academic public catalog). Any reuse must cite upstream publications and avoid redistributing raw CSVs inside CodeGuard AI's repository.
- **Verified Files & Sizes:**
  - `pr-data.csv` (`1.99 MB`, `8,075` rows): Maven Java flaky tests
  - `gr-data.csv` (`0.24 MB`, `1,029` rows): Gradle Java flaky tests
  - `py-data.csv` (`0.29 MB`, `1,618` rows): Python Pytest entries (out of initial Java scope)
  - Auxiliary CSVs: `odr-tests.csv`, `tic-fic-data.csv`, `tso-iso-rates.csv`
- **Columns:** `Project URL, SHA Detected, Module Path, Fully-Qualified Test Name, Category, Status, PR Link, Notes` (categories include `OD`, `ID`, `TD`, `NOD`, `NIO`, etc.).
- **Known Limitations:**
  1. **Positive-only catalog:** Lists detected/fixed flaky tests without non-flaky control tests, execution durations, or full commit histories.
  2. **Category bias:** Heavily populated by `OD` (order-dependent) and `ID` (implementation-dependent) tests surfaced by tools like `iDFlakies` and `NonDex`, which differs from CI timing/concurrency flakiness distributions in FlakeFlagger.

### 4. BugSwarm (`BugSwarm/bugswarm`)
- **Repository:** `https://github.com/BugSwarm/bugswarm`
- **License:** BSD 3-Clause License.
- **Design:** Mined fail-pass CI build pairs (Travis CI and GitHub Actions) packaged into Docker Hub images (`bugswarm/cached-images`) accessed via `bugswarm-client` and REST `DatabaseAPI`.
- **Feasibility Assessment (2026-12-18):**
  1. **Docker requirement:** Running BugSwarm artifacts requires Docker, which cannot execute natively in standard Google Colab (`D-001`) and does not fit our `5.59 GB` local `C:` space.
  2. **API availability check:** Direct query to `https://api.bugswarm.org/v1/artifacts` failed with `WinError 10061` (connection refused) during inspection.
- **Disposition:** **Deferred**. BugSwarm is not required to answer `RQ1`–`RQ4`; we will only revisit it if metadata snapshots become accessible or a Docker-capable Linux machine becomes available later.

---

## Cross-Dataset Protocol (`D-003`)

Because Defects4J excludes flaky tests and FlakeFlagger/IDoFT lack defect-inducing commit histories:
1. **Change-Risk $R(c)$ & Real Regression Ranking:** Evaluated on **Defects4J** (plus clean/benign commit history from the same repositories if needed for binary risk classification—design locked in `T-005`).
2. **Test-Reliability $Q(t)$:** Evaluated on **FlakeFlagger** using strict **project-held-out** splits, with **IDoFT** reserved for category analysis / external positive-case checks.
3. **Joint Reliability-Aware Prioritisation $P(t, c)$:** Evaluated under both (a) pure real Defects4J regression suites and (b) an explicitly labeled **controlled semi-synthetic reliability-injection simulation** grounded in empirical FlakeFlagger pass/fail rates (`NumFailingRuns / 10000`) and execution durations (`ExecutionTime`).

---

## Related Documents

- [RESEARCH_BACKGROUND.md](RESEARCH_BACKGROUND.md)
- [DECISION_LOG.md](DECISION_LOG.md)
- [DATA_DICTIONARY.md](DATA_DICTIONARY.md)
- [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)
