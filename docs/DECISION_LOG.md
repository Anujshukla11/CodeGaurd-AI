# Technical & Research Decision Log

This log records all significant approved architectural, methodological, and engineering decisions, along with open decisions awaiting project owner approval.

---

## Approved Decisions

### D-000: Initial Repository Scaffold & Deferred Subdirectory Strategy
- **Date:** 2026-12-18
- **Status:** APPROVED (Master Project Instructions §8, §15, §17)
- **Context:** Establishing the initial `codeguard-ai` project structure inside `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI` without creating empty implementation files or dozens of empty folders.
- **Alternatives Considered:**
  1. Create the full nested directory tree upfront with empty `.py` files or `.gitkeep` files everywhere.
  2. Create root configuration templates, the `docs/` project memory system, and top-level component directories (`repository_analyzer/`, `ml/`, `benchmark/`, `backend/`, `frontend/`, `github_action/`, `experiments/`, `scripts/`, `docker/`, `tests/`) anchored by concise module `README.md` files, deferring nested subpackages and evidence-dependent research docs (`RESEARCH_BACKGROUND.md`, `DATASETS.md`, `ML_METHODOLOGY.md`, `EXPERIMENTS.md`, `EVALUATION_RESULTS.md`) until their work begins.
- **Advantages & Disadvantages:**
  - *Option 1:* Mirrors the final tree immediately, but violates anti-bloat guidelines and creates empty placeholder stubs.
  - *Option 2:* Keeps Git clean, prevents premature assumptions about subpackage layout or unverified research findings, and tracks module ownership clearly.
- **Chosen Approach:** Option 2.
- **Reason:** Directly satisfies §8, §15 Step 3–4, and §17F while preserving clean modular boundaries.
- **Expected Consequences:** Nested subpackages will be created cleanly when each component enters implementation; the five deferred research documents will be added in Weeks 1–8 as evidence is gathered.

---

## Open Decisions Awaiting Project Owner Approval

### D-001: Compute & Dataset Execution Environment (Windows Host Constraints)
- **Status:** OPEN — Awaiting Discussion
- **Context:** Local environment inspection (2026-12-18) found Windows host, only **5.59 GB free disk space on `C:`**, workspace inside **OneDrive**, **JDK 25.0.2** only (no JDK 8/11), no Maven/Gradle/Docker/SVN, and WSL with no installed distro. Heavy Java benchmarks (Defects4J requires Linux/macOS/WSL + Perl + SVN + JDK 8/11; BugSwarm relies on Docker images) cannot run natively on the current Windows setup without disk/environment changes.
- **Options:** To be reviewed with project owner (Hybrid Local+Cloud/WSL vs. Full Local WSL2+Docker after disk cleanup vs. Cloud-first benchmark execution).

### D-002: Java Source Code Parsing & Test-Mapping Strategy
- **Status:** OPEN — Awaiting Discussion
- **Context:** Component 1 requires extracting changed classes/methods, dependency graphs, and test mappings for Java repositories.
- **Options:** `tree-sitter-java` (Python-native AST) vs. `JavaParser` (JVM semantic symbol solver) vs. Hybrid (`tree-sitter-java` + optional JaCoCo/Surefire XML coverage ingestion).

### D-003: Cross-Dataset Evaluation & Joint Prioritisation Protocol
- **Status:** OPEN — Awaiting Discussion
- **Context:** Defects4J, FlakeFlagger, IDoFT, and BugSwarm have distinct schemas, labels, and collection methodologies; merging them directly violates research validity.
- **Options:** Decoupled component evaluation + controlled semi-synthetic reliability-injection protocol vs. longitudinal single-repo CI mining vs. independent single-task benchmarks only.
