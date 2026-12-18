# Known Limitations

This document tracks known architectural, methodological, data, and environmental limitations honestly throughout the project lifecycle.

## 1. Environment & Infrastructure Constraints (Verified 2026-12-18)
- **Severely limited local disk space (`5.59 GB` on `C:`):** Heavy dataset extraction and Java 11 Defects4J execution are offloaded to **Google Colab** (`D-001`). Local execution is restricted to Python analysis, compact datasets, FastAPI, React, and unit tests.
- **OneDrive-synced workspace path:** Keeping the repository in OneDrive (`D-004`) requires storing Python `.venv/` and raw/processed `DATA_DIR` folders outside OneDrive to prevent file locking and cloud quota bloat.
- **Docker workloads unsupported in Colab & local host:** Standard Google Colab does not provide a Docker daemon, and the local machine has no Docker or WSL distro. Consequently, Docker-packaged benchmarks (BugSwarm) cannot be executed in the current setup.

## 2. Dataset & Benchmark Limitations (Verified `T-004`)
- **No unified real-world joint benchmark:**
  - **Defects4J (`v3.0.1`)** explicitly **excludes flaky and broken tests** and manually minimizes bug-fixing patches, omitting benign PR commits.
  - **FlakeFlagger (Zenodo `4450723`)** provides snapshot features and 10,000-run flakiness rates across 24 Java projects (~3.6% flaky), but lacks longitudinal commit-by-commit regression histories.
  - **IDoFT** contains positive-only flaky test rows (`pr-data.csv`, `gr-data.csv`) without negative controls, durations, or an explicit `LICENSE` file in its repo root.
  - **BugSwarm** requires Docker and its REST API (`api.bugswarm.org`) returned connection refused during 2026-12-18 inspection (`DEFERRED`).
- **Simulation disclosure (`D-003`):** Joint reliability-aware prioritization under varying flakiness rates will combine real Defects4J regression suites with an explicitly labeled semi-synthetic flakiness-injection simulation rather than claiming joint real-world observations.
- **Temporal & cross-project leakage risks:** Snapshot features (such as FlakeFlagger's `hIndexModificationsPerCoveredLine_window*`) must use strict **project-held-out** validation; commit-level risk features must obey chronological cutoffs.

## 3. Parsing & Epistemic Scope Limitations (`D-002` & Design)
- **Syntax-level static AST (`tree-sitter-java`):** Without `JaCoCo` XML coverage, static call/dependency matching cannot fully resolve dynamic dispatch or complex cross-package inheritance hierarchies.
- **Java-only initial support:** Multi-language support is out of scope for the core 12-week deliverable.
- **Probabilistic recommendations only:** Risk scores, reliability scores, and failure classifications represent calibrated decision support, never definitive defect proof or root-cause guarantees.
- **No implemented pipeline yet:** Functional code modules remain `NOT STARTED` while foundation tasks (`T-005`, `T-006`) conclude.
