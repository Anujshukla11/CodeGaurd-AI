# Project Task Board

Allowed statuses: `NOT STARTED`, `IN PROGRESS`, `BLOCKED`, `IN REVIEW`, `COMPLETED`, `DEFERRED`.

Workstream tags: **`RESEARCH-CRITICAL`**, **`PRODUCT-CRITICAL`**, **`CORE-FOUNDATION`**, **`EXTENSION (DEFERRED)`**.

---

## Historical Tasks (`M1`–`M2` Completed & Superseded Roadmap Items)

| Task ID | Workstream | Description | Priority | Status | Dependencies | Owner | Acceptance Criteria |
|---|---|---|---|---|---|---|---|
| **T-001** | `CORE-FOUNDATION` | Inspect environment, initialize `codeguard-ai` repo, Git, and documentation memory scaffold | P0 | **COMPLETED** | None | Orchestrator | Clean repo on `main`, `.gitignore` verified, zero secrets (`8d914ec`) |
| **T-002** | `CORE-FOUNDATION` | Discuss and approve Decisions `D-001`–`D-004` | P0 | **COMPLETED** | T-001 | User + Orchestrator | Logged in `DECISION_LOG.md`; `LICENSE` added; `BLK-001` resolved |
| **T-003** | `RESEARCH-CRITICAL` | Literature & prior-art review (incl. BugPrioritizeAI) → `docs/RESEARCH_BACKGROUND.md` | P0 | **COMPLETED** | T-001 | Orchestrator | Primary citations verified; gap matrix documented |
| **T-004** | `RESEARCH-CRITICAL` | Inspect Defects4J, FlakeFlagger, IDoFT, BugSwarm → `docs/DATASETS.md` | P0 | **COMPLETED** | T-002 | Orchestrator | 4 datasets inspected; BugSwarm deferred (`T-032`) |
| **T-005** | `RESEARCH-CRITICAL` | Lock leak-free temporal & cross-project validation protocol → `docs/EXPERIMENTS.md` | P0 | **COMPLETED** | T-002–T-004 | Orchestrator | Splits, leakage guards, baselines, budgets locked |
| **T-006** | `CORE-FOUNDATION` | Configure external Python venv (outside OneDrive), pin M1–M2 deps, Colab pilot bridge | P0 | **COMPLETED** | T-002 | Orchestrator | External venv running `pytest` cleanly; Colab bridge ready |
| **T-007** | `CORE-FOUNDATION` | Implement `repository_analyzer/` v1 + unit tests | P1 | **COMPLETED** | T-006 | Orchestrator | 11/11 v1 tests pass (`b7d6355`); audit gaps tracked under `ISS-005` / `T-016` |
| **T-008** | `RESEARCH-CRITICAL` | Ingest FlakeFlagger (`EXP-Q-001`) + Defects4J 5-project traces + preliminary `EXP-R-001` & `EXP-P-001` | P1 | **COMPLETED** *(Preliminary)* | T-004–T-006 | ML Engineer + User | Verified JSON logs saved (`40734af`); `EXP-R-001`/`EXP-P-001` marked preliminary pending `T-017`/`T-018` |

*(Original placeholder tasks `T-009`–`T-015` are decomposed below into concrete `T-016`–`T-027` aligned with approved Decisions `D-005`–`D-009`.)*

---

## Active & Planned Tasks (`D-005`–`D-009` Concrete Plan)

### Hard Prerequisite Order Notice
> **`T-016` (`repository_analyzer/` fixes for `ISS-005`) MUST finish before `T-020` (`architecture_intelligence/`) or `T-018` (`EXP-P-002`).** Architecture coupling, propagation paths, and static test selection cannot be trusted until `imports_pkg` cliques are excluded from propagation, field/param/return/`throws` types and `@Override` relationships are extracted, overloaded methods are disambiguated, and edge provenance tags exist.

| Task ID | Workstream | Description | Priority | Status | Dependencies | Owner | Acceptance Criteria |
|---|---|---|---|---|---|---|---|
| **T-016** | `CORE-FOUNDATION` | Fix `repository_analyzer/` AST & graph gaps (`ISS-005`): extract field/param/return/`throws` types, `@Override`, overload-safe method signatures, `syntax_direct`/`inferred_heuristic`/`package_wildcard` provenance tags; exclude wildcard cliques from default impact propagation | P0 | **COMPLETED** | T-007, `D-005` | Orchestrator | Verified (`35 passed in 25.56s`); non-clique, overload, contract & provenance tests pass |
| **T-017** | `RESEARCH-CRITICAL` | Fix SZZ label noise, `50k` truncation (`--numstat`), empty diffs, & verification-latency leakage (`ISS-001`, `ISS-002`); rebuild SZZ v2 & run `EXP-R-002` (per-project + pooled chronological & cross-project, preserving `EXP-R-001`) | P0 | **COMPLETED** | T-008, `D-008` | ML Engineer | Verified (`37 passed`), `szz_v1_vs_v2_audit.json` & `exp_r_002_results.json` logged, `EXP-R-001` untouched, residual `19.2x` size confound & low-power splits documented honestly |
| **T-018** | `RESEARCH-CRITICAL` | Fix `EXP-P-001` fairness (`static_only` vs `static_plus_coverage`, dampened cost norm, remove fix-patch risk input — `ISS-003`), add adversarial overlapping flaky tests + historical fault catches (`ISS-004`), add paired Wilcoxon & bootstrap CIs; run `EXP-P-002` & `EXP-P-SIM-002` (preserving `EXP-P-001`) | P0 | **COMPLETED** | T-016, T-017, `D-008` | ML Engineer | Verified (`40 passed in 19.71s`), `exp_r_002_fold_audit.json`, `prioritization_candidates_v2.parquet`, & `exp_p_002_results.json` logged; `EXP-P-001` preserved intact |
| **T-018.1** | `RESEARCH-CRITICAL` | Forensic research direction & methodology reassessment checkpoint → `docs/RESEARCH_REASSESSMENT.md` + `D-010` | P0 | **COMPLETED** | T-018 | Orchestrator | Root causes proven directly on v2 data; verified primary refs cited; `D-010` Option 2 approved with qualifications |
| **T-019** | `RESEARCH-CRITICAL` | Refine `Q(t)` reliability (`EXP-Q-002`: cold-start snapshot prior + sequential Beta-Binomial live CI updater & runtime variance support) + author `docs/ML_METHODOLOGY.md` | P1 | **COMPLETED** | T-008, T-017 | ML Engineer | Verified (`49 passed`), `adaptive_ece`/`brier_skill_score`/`safe_log_loss`/`temperature` + `sequential.py` tested, `exp_q_002_results.json` logged (honest negative/inconclusive calibration & `kappa` findings), `ML_METHODOLOGY.md` complete |
| **T-020** | `CORE-FOUNDATION` | Build adjusted lean `architecture_intelligence/` (`D-005`, `D-010`): field-variable→type receiver mapping (`this.authService.verify()`), separated structural/contract/method-call/test/`co_change` layers, configurable `max_hops` (default `2`), justified metrics (`Ca`, `Ce`, Instability, centrality, call-cohesion proxy), typed propagation paths, and **3 distinct risks** (`Component`, `Change`, `Propagation`) | P0 | **COMPLETED** | **T-016**, `D-010` | Orchestrator | Verified (`45 passed in 11.97s`); `this.field.method()` resolves as `syntax_direct` w/ overload ambiguity downgraded to `inferred_heuristic`; co-change separated (`< cutoff_ts`); configurable `max_hops` tested for `1..4`; 3 risk dataclasses distinct w/ `missing_inputs` |
| **T-021** | `RESEARCH-CRITICAL` (`RQ5`) | **`EXP-P-003` & `EXP-R-003`:** Compare hops `1/2/3/4` (recall, non-trigger noise, candidate size), two-stage impact selection + diversity-aware Stage-2 vs flat baselines, tiered/secondary coverage fusion (preserving negative `Cli` case), and architectural features in `R(c)`. Always report 5-project macro, `Lang` vs non-`Lang`, random-tie vs duration-tie, equal budgets | P1 | **COMPLETED** | T-017, T-018, T-020 | ML Engineer | Verified (`47 passed in 12.63s`); `prioritization_candidates_v3.parquet` & `szz_v2_arch_features.parquet` built (`parent_ts_le_commit=1132/1132`), `exp_p_003_results.json` & `exp_r_003_results.json` logged, all prior artifacts untouched; honest mixed/inconclusive results reported |
| **T-022** | `PRODUCT-CRITICAL` | Build deterministic-first `change_planner/` (`D-005`, `D-007`): AST/BM25 seed retriever, 5-category file recommender (w/ evidence & provenance), prerequisite task DAG + topological sort, Stage-B **`plan-vs-diff`**, human approve/edit model, and optional pluggable LLM adapter interface (disabled by default) | P1 | NOT STARTED | T-020, `D-007` | Orchestrator | Works 100% offline with no LLM API key; classifies all 5 categories; flags missed dependencies & unplanned edits in `plan-vs-diff`; unit/integration tests pass |
| **T-023** | `RESEARCH-CRITICAL` | **`EXP-F-001` (`H4`):** Build `ml/failure_analysis/` (4-way cautious triage + **non-punitive** flaky-candidate flagging & selective rerun policy vs blind `I*Q` demotion) and `ml/explainability/` (structured signal breakdown, graph/history evidence, SHAP where justified, uncertainty/missing-data flags) | P1 | **IN REVIEW** *(Audit Remediated; Full Run Held)* | T-018, T-019, T-020 | ML Engineer | Oracle leakage removed, chronological `S7`, multi-canary probe + attribution, authoritative YAML + separate `P5` LOPO + `--overwrite`/gate, `10` `T-023` tests (`59/59` total pytest); **awaiting approval to push & run `--approved-full-run`** |
| **T-024** | `PRODUCT-CRITICAL` | Build `backend/` FastAPI service + **portable persistence layer** (SQLite MVP behind clean repository/DAO interfaces ready for future PostgreSQL per `D-006`) + API/DB tests + `API_DOCUMENTATION.md` & `DATABASE_SCHEMA.md` | P1 | NOT STARTED | T-020, T-022, T-023 | Backend Engineer | Clean REST contracts covering analysis, graph, planning, plan-vs-diff, risk, prioritisation, reliability, failures; zero SQLite-specific SQL leaking into domain services; tests pass |
| **T-025** | `PRODUCT-CRITICAL` | Build lean `frontend/` React + TypeScript dashboard covering Repo Overview, Architecture Explorer, Change Planning (+ approve/edit + plan-vs-diff), Impact & 3-Risk View, Prioritised Tests & Reliability, Failure Analysis, and Evaluation Summary | P1 | NOT STARTED | T-024 | Frontend Engineer | Builds cleanly, connects to FastAPI backend, visually highlights direct/indirect/test nodes, stays usable without LLM API |
| **T-026** | `PRODUCT-CRITICAL` | Build `github_action/` CI integration + local non-PR demo on a selected real Java repo + update `REPRODUCIBILITY.md` | P1 | NOT STARTED | T-024, T-025 | Backend + QA | End-to-end local demo & GitHub Actions workflow verified; clean artifact reproducibility instructions |
| **T-027** | `PRODUCT-CRITICAL` | Final evaluation audit, documentation sync, architecture diagram, research report, demo video, README, and release tag | P1 | NOT STARTED | T-021, T-023, T-026 | Orchestrator + QA | All tests pass; preliminary vs final results cleanly labeled; zero unverified claims |

---

## Deferred Extensions (`D-006` — Not Removed From Product Vision)

| Task ID | Workstream | Description | Status | Reason Deferred |
|---|---|---|---|---|
| **T-028** | `EXTENSION (DEFERRED)` | Real-time IDE / LSP file watcher ("During Coding" live mode) | **DEFERRED** | Core MVP uses Git `plan-vs-diff` (`T-022`) instead |
| **T-029** | `EXTENSION (DEFERRED)` | PostgreSQL persistence adapter & multi-user deployment | **DEFERRED** | SQLite MVP behind portable DAO interface (`T-024`) |
| **T-030** | `EXTENSION (DEFERRED)` | Multi-language AST parsers beyond Java | **DEFERRED** | Focus on Java quality first |
| **T-031** | `EXTENSION (DEFERRED)` | GNN-based risk propagation / PyTorch deep rankers | **DEFERRED** | Establish strong graph-feature & tree baselines first |
| **T-032** | `EXTENSION (DEFERRED)` | BugSwarm Docker integration & formal large-scale user study | **DEFERRED** | Disk (`4.57 GB`) / Docker / participant scope limits |
| **T-033** | `RESEARCH-OPTIONAL` | **`EXP-CI-001` (Time-Boxed Feasibility):** Evaluate `RTPTorrent` (CC-BY-4.0, `~5.0 GB` zip on Zenodo — Colab-only extraction) on 3–5 Java repos for availability, license, history completeness, chronology, test ID consistency, failure-label quality, duration availability, temporal leakage, & sample sufficiency. Do **not** block main roadmap or mix with Defects4J | **NOT STARTED** *(Optional, Time-Boxed)* | Approved per `D-010`; stop cleanly & document if inadequate |
