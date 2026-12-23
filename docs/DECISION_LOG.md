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

---

### D-005: Expanded Platform Architecture (`repository_analyzer/` + `architecture_intelligence/` + `change_planner/`)
- **Date:** 2026-12-21
- **Status:** APPROVED (by Project Owner)
- **Context:** Expanded CodeGuard AI positioning (*An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform*) adds Before-Coding Change Planning, During-Coding Plan-vs-Diff Awareness, and first-class Architecture Intelligence alongside After-Coding Risk Analysis & Regression Testing.
- **Alternatives Considered:**
  1. Keep everything inside `repository_analyzer/` (causes module bloat and mixes low-level parsing with architecture/planning logic).
  2. Rewrite `repository_analyzer/` from scratch (wastes verified parsing/Git/XML code).
  3. Retain and improve `repository_analyzer/` for extraction, and add two lean, focused modules (`architecture_intelligence/` and `change_planner/`) sharing the same typed repository entities.
- **Chosen Approach:** Option 3.
- **Conditions:** Modules must share canonical repository entities/contracts without duplicating parsing or graph logic; keep module layouts minimal with no empty stubs or unnecessary abstractions.
- **Expected Consequences:** Fix `repository_analyzer/` AST/graph gaps (`ISS-005`) first (`T-016`), then build `architecture_intelligence/` (`T-020`) and `change_planner/` (`T-021`) cleanly on top.

---

### D-006: Scope Prioritization, SQLite-First Portable Persistence & Deferred Extensions
- **Date:** 2026-12-21
- **Status:** APPROVED WITH CONDITIONS (by Project Owner)
- **Context:** Local `C:` drive has `4.57 GB` free space (`RSK-001`), and the expanded vision exceeds a single-student 12-week budget if built with full enterprise infrastructure upfront.
- **Chosen Approach:**
  - Commit to **Research-Critical** (fixing `ISS-001`–`ISS-004`, statistical rigor, `failure_analysis/`, `explainability/`) and **Core MVP** (lean `architecture_intelligence/`, `change_planner/` including **`plan-vs-diff`**, FastAPI backend, lean React dashboard, GitHub Action demo).
  - Use **SQLite** for the initial local MVP persistence layer.
  - Defer (do **not** permanently remove from product vision): real-time IDE/LSP integration, multi-language support beyond Java, GNNs, Docker-heavy infrastructure, BugSwarm, and formal large-scale developer user studies.
- **Conditions:** Persistence layer must remain modular/abstracted behind clean repository/DAO interfaces (e.g., SQLAlchemy / parameterized port) so PostgreSQL can replace SQLite in the future without rewriting domain logic. `plan-vs-diff` remains inside the core change-planning workflow.

---

### D-007: Deterministic Engineering Intelligence Core + Optional LLM Assistance Layer
- **Date:** 2026-12-21
- **Status:** APPROVED — OPTION A (by Project Owner)
- **Context:** LLM integration carries API cost, privacy, reproducibility, and hallucination risks (`RSK-010`).
- **Alternatives Considered:**
  1. **Option A:** Deterministic / validated-ML engineering intelligence layer works 100% independently of any LLM API; LLM is an optional pluggable adapter consuming structured JSON outputs only.
  2. **Option B:** Require a live LLM API key for core change planning and explanations.
- **Chosen Approach:** **Option A**.
- **Conditions:** AST parsing, architecture graph, component/change/propagation risk, change planning, and test prioritisation must never depend on an external LLM API. An optional LLM may only translate natural-language requests into structured queries and explain verified evidence—never invent files, dependencies, tests, or scores.

---

### D-008: Research Integrity Remediation (`ISS-001`–`ISS-004`) & Architecture-Aware `RQ5`
- **Date:** 2026-12-21
- **Status:** APPROVED (by Project Owner)
- **Context:** Audit on `2026-12-21` uncovered SZZ `12.9x` size confound & `50k` truncation (`ISS-001`), verification-latency leakage (`ISS-002`), mixed static-vs-coverage comparison in `EXP-P-001` (`ISS-003`), and ideal flaky/fault separation in `EXP-P-SIM` (`ISS-004`).
- **Chosen Approach:**
  - Fix `ISS-001`–`ISS-004` before treating `EXP-R-001` or `EXP-P-001` as reliable research findings.
  - Add **Architecture-Aware Impact Analysis** as a **secondary research question (`RQ5`)** without replacing `RQ1`–`RQ4`.
- **Conditions:**
  - Preserve `EXP-R-001` and `EXP-P-001` verbatim as **historical preliminary baselines** (do not overwrite or erase JSONs/logs).
  - Do not force statistical significance claims when sample size does not support them; report paired tests (e.g., Wilcoxon), confidence intervals, effect sizes, and honest limitations.

---

### D-009: Governance Documentation (`AGENTS.md`) & Status Reconciliation
- **Date:** 2026-12-21
- **Status:** APPROVED (by Project Owner)
- **Chosen Approach:** Create root `AGENTS.md`, reconcile stale status across `ROADMAP.md`, `SYSTEM_ARCHITECTURE.md`, `EVALUATION_RESULTS.md`, `EXPERIMENT_LOG.md`, `MILESTONES.md`, `TASKS.md`, `PROJECT_STATUS.md`, `HANDOFF.md`, and `README.md` while preserving historical progress. Mark `EXP-R-001` and `EXP-P-001` clearly as *preliminary*.

---

### D-010: Research Direction Adjustment After `T-018.1` Forensic Reassessment
- **Date:** 2026-12-23
- **Status:** **APPROVED — OPTION 2 (WITH QUALIFICATIONS, by Project Owner)**
- **Context:** Forensic checkpoint `T-018.1` ([RESEARCH_REASSESSMENT.md](RESEARCH_REASSESSMENT.md)) explained why `dampened_joint` vs. `relevance_only` was insignificant (`+0.0142`, `nz=2`), why `relevance_only` already got `R@10%=0.710` (`44.7%` ties broken by duration + `Lang` `42.6%` share scoring `0.908` vs `0.564` non-`Lang` + `125/141` single-trigger bugs), why coarse coverage hurt `Cli` (`312/316` non-triggers boosted to `0.85`), and why hops `3–4` produced `1,317` non-triggers with `0` real triggers.
- **Alternatives Considered:**
  1. **Continue unchanged:** Build `T-020` as originally drafted and keep tuning scalar `(R*I*Q)/D` weights.
  2. **Pivot to Two-Stage Impact Selection + Non-Punitive Reliability Triage + Adjusted `T-020` (Approved):** Stage-1 provenance-aware impact selection → Stage-2 diversity/component-aware budget-constrained selection + non-punitive flaky triage (`flag/selective rerun` instead of blind `I*Q` demotion).
  3. **Optional `RTPTorrent` Feasibility Investigation (`EXP-CI-001`, Approved as Time-Boxed Side Track):** Assess availability, licensing, completeness, chronology, label quality, durations, and leakage on 3–5 Java repos without blocking the main roadmap.
- **Approved Qualifications (Mandatory):**
  1. **Configurable hop depth:** `max_hops = 2` is the *default*, NOT a hard-coded limit. Compare hops `1, 2, 3, 4` experimentally, reporting trigger recall, non-trigger noise, and candidate-set size.
  2. **Field-variable → type receiver mapping:** Resolve calls such as `this.authService.verify()` without guessing generic method names.
  3. **Coverage fusion:** Replace `max(I_v2, 0.85 * cov)` with tiered/secondary coverage fusion; preserve negative `Cli` result and do not claim universal benefit.
  4. **Mandatory evaluation standards:** Always report 5-project macro averages, `Lang` vs non-`Lang` splits, random-tie vs duration-tie sensitivity, identical candidate/information access, equal execution budgets, precision & recall filtering consequences, and incremental benefit proof for diversity selection.
  5. **`EXP-CI-001` isolation:** Time-boxed feasibility only; keep `RTPTorrent` strictly separate from Defects4J; do not assume `LambdaMART` will be used; stop and document if inadequate.
  6. **3 separated risks in `T-020`:** Keep `Component Risk`, `Change Risk`, and `Propagation Risk` distinct; do not start `T-022` during `T-020`.

---

### D-011: Repository Data Engine Architecture Approved in Principle (Implementation Held)
- **Date:** 2026-12-23
- **Status:** **APPROVED IN PRINCIPLE — ARCHITECTURE ONLY (NO DOWNLOADS, NO DEPS, NO IMPLEMENTATION)**
- **Context:** Long-term direction to move beyond pre-existing benchmark datasets alone while preserving strict evaluation validity and security.
- **Decision:** Keep two strictly separate capabilities: (A) offline repository dataset construction (`repository_data_engine/`) and (B) unseen-repository inference (`repository_analyzer/` + `architecture_intelligence/` without assuming training labels).
- **Retained Module Boundaries:**
  - `repository_analyzer/`: source-code parsing & diff analysis.
  - `architecture_intelligence/`: architecture, dependency graphs, and structural/impact metrics.
  - `benchmark/`: curated third-party benchmark datasets & experiments.
  - `repository_data_engine/` *(proposed, not created)*: acquisition, metadata, historical label provenance, eligibility/quality checks, reproducible dataset snapshots.
- **Required Conditions:** Honest 4-repo primary Maven cohort (not padded to 5–8), strict Defects4J contamination guard (`commons-lang` never in `test_unseen`), license/build verification separated from dataset suitability, explicit minimum history/test/version/label gates, salted SHA-256 author hashing, label provenance/confidence preservation, and structural dependencies kept separate from historical co-change. See [REPOSITORY_DATA_ENGINE_PROPOSAL.md](REPOSITORY_DATA_ENGINE_PROPOSAL.md).

---

### D-012: `T-019` Closed & `T-023` (`EXP-F-001`) Approved With Design Amendments
- **Date:** 2026-12-23
- **Status:** **APPROVED (`T-019` CLOSED; `T-023` IMPLEMENTATION ONLY — FULL RUN HELD FOR REVIEW)**
- **Key Safeguards:**
  - `T-019` preserved intact (`origin/main` @ `57c82cb`); `EXP-Q-002` Track B empirical-rate simulation caveat and negative findings remain explicit.
  - `EXP-F-001`: distinguish Monte Carlo seed variance vs bug-instance variance vs 5-project variance (never call `20 × 141 = 2,820` independent real-world observations); strict LOPO threshold tuning with fixed vs tuned params explicitly labeled; hard failure-safety invariants (`Fail→Fail` stays `regression_associated` & never degrades `Q(t)`; `Fail→Pass` never erases initial failure; sole coverers never dropped); fair total+rerun budgets with causal canary probe selecting strictly from already-failed tests. See [EXP_F_001_DESIGN.md](EXP_F_001_DESIGN.md).
- **Post-Audit Remediation (`2026-12-23`, local on top of `9bda6ec`):** Replaced oracle `bug.fault_tests` `sole_coverers` with pre-execution static `covered_impacted_prod` (`None`/`"unknown"` when unavailable); stored chronological `prior_history` sequences for `S7` drift; upgraded canary probe to `>=2` distinct already-failed probes with explicit `canary_test_names`/`canary_cost_seconds`, estimator update, and non-freezing ambiguous/budget-blocked handling; wired authoritative YAML budgets/sweeps/metadata/`--overwrite`/exit-`2` gate; added independent `P5` LOPO tuning (`p5_separate_lopo_tuning: true`); and added `P3` `k=1/k=2` capped/uncapped references. Full `EXP-F-001` run remains held for review.
