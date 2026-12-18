# Known Limitations

This document tracks known architectural, methodological, data, and environmental limitations honestly throughout the project lifecycle.

## Current Known Limitations (Project Start — 2026-12-18)

### 1. Environment & Infrastructure Constraints (Verified)
- **Severely limited free disk space (`5.59 GB` on `C:`):** Insufficient for storing large raw datasets, multiple JDK versions, Maven caches, WSL images, and BugSwarm Docker containers locally without freeing disk space or offloading compute.
- **OneDrive-synced workspace path:** `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI` is inside OneDrive, which can introduce file-locking issues for `.git`, virtual environments, `node_modules`, and SQLite databases, and consumes cloud sync quota.
- **JDK version mismatch for legacy benchmarks:** Only `JDK 25.0.2` is installed, with no `mvn`, `gradle`, `svn`, `docker`, or active WSL distro. Legacy Java benchmarks such as Defects4J typically require Linux/WSL + Perl + SVN + JDK 8/11.

### 2. Data & Benchmark Limitations (Pending Full Verification)
- **No unified real-world joint dataset verified yet:** Defects4J focuses on reproducible bugs/regressions, while FlakeFlagger and IDoFT focus on flaky tests. Direct row-level merging without verified shared provenance is invalid.
- **Temporal & cross-project leakage risks:** Historical defect and flakiness features are highly vulnerable to look-ahead leakage if commit timestamps and project boundaries are not strictly enforced.

### 3. Scope & Epistemic Limitations (By Design)
- **Java-only initial support:** Multi-language parsing and build integration are out of scope for the core 12-week deliverable.
- **Probabilistic recommendations only:** Risk scores, reliability scores, and failure classifications are decision-support signals, not guarantees of defect absence or root-cause certainty.
- **No implemented pipeline yet:** All ML models, repository analysis tools, APIs, and UI components are currently unimplemented (`NOT STARTED`).
