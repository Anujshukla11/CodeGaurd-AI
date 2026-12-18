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
  2. Create root configuration templates, the `docs/` project memory system, and top-level component directories anchored by concise module `README.md` files, deferring nested subpackages and evidence-dependent research docs until their work begins.
- **Advantages & Disadvantages:** Option 1 mirrors the final tree immediately but creates empty stubs. Option 2 keeps Git clean and avoids premature assumptions.
- **Chosen Approach:** Option 2.
- **Reason:** Directly satisfies §8, §15 Step 3–4, and §17F while preserving clean modular boundaries.
- **Expected Consequences:** Nested subpackages will be created cleanly when each component enters implementation; evidence-dependent research documents are created once literature review, dataset inspection, and experiments begin.

---

### D-001: Compute & Dataset Execution Environment (Hybrid Local Windows + Google Colab)
- **Date:** 2026-12-18
- **Status:** APPROVED (by Project Owner)
- **Context:** Local environment inspection (2026-12-18) found Windows host, **`5.59 GB` free disk space on `C:`**, workspace inside OneDrive, **JDK `25.0.2`** only (no JDK 8/11), no Maven/Gradle/Docker/SVN, and WSL with no installed distro. Heavy Java benchmarks (e.g., Defects4J, BugSwarm) cannot run natively on the local host without exhausting `C:` disk space.
- **Alternatives Considered:**
  1. **Option A — Hybrid Local Dev + Google Colab Execution:** Develop Python ML pipelines, FastAPI, React, and lightweight analysis locally on Windows; execute heavy Linux/legacy-JDK dataset extraction (e.g., Defects4J) in Google Colab and export compact gitignored CSV/Parquet feature tables back to the local machine.
  2. **Option B — Full Local WSL2 + Ubuntu + SDKMAN (JDK 8/11) + Docker:** Requires freeing 30–50+ GB on `C:` and maintaining local Linux/Docker VM images.
  3. **Option C — Pre-Extracted Tabular Subsets Only:** Avoid running live Java benchmarks altogether.
- **Advantages & Disadvantages:**
  - *Option A:* Preserves scarce local disk space, decouples raw mining (`benchmark/`) from modeling (`ml/`), and allows real Linux/JDK execution in Colab; however, adds a manual export/sync step and cannot run Docker-daemon workloads (such as BugSwarm containers) inside standard Colab.
  - *Option B:* Full offline local control, but infeasible under current `5.59 GB` disk limit.
  - *Option C:* Minimal friction, but loses dynamic coverage/duration trace extraction.
- **Chosen Approach:** **Option A (Hybrid Local Windows + Google Colab)**.
- **Reason:** Best balance of zero local disk exhaustion, access to Linux/JDK tooling via Google Colab, and smooth local product development.
- **Expected Consequences:**
  - Raw dataset downloads and Colab extraction notebooks/scripts live under `benchmark/` and keep extracted artifacts in gitignored local storage.
  - Python virtual environments (`.venv/`) and large data caches must be placed outside OneDrive (e.g., under `%LOCALAPPDATA%` or `C:\venvs\`) to avoid OneDrive sync locks even though the repo remains at `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`.
  - BugSwarm's Docker compatibility under Colab must be assessed in `T-004` (`DATASETS.md`); standard Colab does not provide a native Docker daemon.

---

### D-002: Java Source Code Parsing & Test-Mapping Strategy (`repository_analyzer/`)
- **Date:** 2026-12-18
- **Status:** APPROVED (by Project Owner)
- **Context:** Component 1 must extract changed classes/methods from Git diffs, construct dependency graphs, and map tests to relevant code across Java projects with varying JDK versions.
- **Alternatives Considered:**
  1. **Option A — `tree-sitter-java` (Pure Python AST):** Fast, build-agnostic syntax parsing without JVM/Maven classpath setup, but no cross-file type resolution.
  2. **Option B — `JavaParser` CLI / Subprocess:** Full semantic symbol resolution via JVM, but slower and brittle when target repositories fail to compile or require legacy JDKs/classpaths.
  3. **Option C — Two-Tier Hybrid (`tree-sitter-java` static core + optional `JaCoCo`/`Surefire` XML ingestion):** Always-available fast static AST + Git diff + `NetworkX` dependency graph in Python, enriched by dynamic `JaCoCo` coverage and JUnit `Surefire` duration/outcome XML logs when available.
- **Advantages & Disadvantages:** Option C works even when a repository cannot be built locally, keeps the runtime stack pure Python, and naturally supports ablation comparisons between static-only and coverage-enriched features. Trade-off is handling static-vs-coverage feature availability cleanly in inference and training.
- **Chosen Approach:** **Option C (Two-Tier Hybrid)**.
- **Reason:** Resilient across diverse Java versions, fast in CI and local demos, and directly enables research ablations on coverage vs. static impact.
- **Expected Consequences:** `repository_analyzer/` will implement `tree-sitter-java` + `GitPython` + `NetworkX` core extractors plus optional `JaCoCo`/JUnit XML parsers, explicitly flagging when dynamic coverage is unavailable.

---

### D-003: Cross-Dataset Alignment & Joint Prioritisation Protocol
- **Date:** 2026-12-18
- **Status:** APPROVED (by Project Owner)
- **Context:** Defects4J, FlakeFlagger, IDoFT, and BugSwarm have distinct schemas, unit granularities, and label semantics; merging them row-for-row as joint real observations would invalidate the research.
- **Alternatives Considered:**
  1. **Option A — Decoupled Component Evaluation + Explicitly Labeled Semi-Synthetic Joint Benchmark:** Evaluate Change-Risk $R(c)$ independently on defect benchmarks (temporal/project-held-out splits), evaluate Test-Reliability $Q(t)$ independently on FlakeFlagger/IDoFT (project-held-out splits), and evaluate joint prioritisation $P(t,c)$ on both real bug-exposing test suites and a transparently labeled controlled semi-synthetic flakiness-injection protocol grounded in empirical FlakeFlagger/IDoFT rates.
  2. **Option B — Longitudinal Single-Repo CI Mining:** Scrape real commits, failures, and reruns from active OSS GitHub Actions workflows alongside component datasets.
  3. **Option C — Independent Single-Task Benchmarks Only:** Never evaluate reliability-aware joint prioritization.
- **Advantages & Disadvantages:** Option A preserves strict label integrity and directly enables controlled budget & flakiness ablations (`H1`–`H4`), though semi-synthetic injection must never be misreported as real joint observations. Option B has high scraping fragility/schedule risk for Weeks 1–8 and can serve as an optional Week 11 validation extension. Option C fails to evaluate the core thesis.
- **Chosen Approach:** **Option A (Primary Protocol)**, with optional lightweight real-repo validation reserved for Week 11.
- **Reason:** Rigorous research integrity without conflating incompatible dataset schemas.
- **Expected Consequences:** All semi-synthetic joint runs must be separated from real single-dataset metrics in `EXPERIMENTS.md`, `EXPERIMENT_LOG.md`, and `EVALUATION_RESULTS.md`.

---

### D-004: Workspace Location & Open-Source License
- **Date:** 2026-12-18
- **Status:** APPROVED (by Project Owner)
- **Context:** Project owner confirmed keeping the repository inside `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai` and delegated choice of an appropriate open-source license for original CodeGuard AI source code.
- **Chosen Approach:**
  - Keep project source files in `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`, while configuring local Python virtual environments (`.venv`) and large raw/processed data directories outside OneDrive sync paths.
  - Adopt the **MIT License** (`LICENSE`) for original CodeGuard AI code.
- **Reason:** MIT is standard, permissive, well-suited for student research/portfolio software, and clearly separated from upstream third-party dataset licenses (which remain governed by their own licenses and must not be committed to the repository).
- **Expected Consequences:** `LICENSE` added to project root; `SETUP_GUIDE.md` will instruct creating Python virtual environments outside OneDrive.
