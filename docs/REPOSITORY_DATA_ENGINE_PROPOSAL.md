# Architectural Proposal — Real GitHub Repository Data Engine

> **Status:** **PROPOSAL ONLY — AWAITING REVIEW (NO DOWNLOADS, NO NEW DEPENDENCIES, NO IMPLEMENTATION)**  
> **Date:** 2026-12-23  
> **Purpose:** Define a principled, leak-free, security-aware architecture enabling CodeGuard AI to (A) learn from real GitHub repositories and (B) analyse previously unseen repositories without requiring training labels.

---

## 1. Why This Engine Is Needed (vs. Relying Only on Existing Benchmarks)

| Dimension | Existing Benchmarks (`Defects4J` + `FlakeFlagger`) | Real GitHub Repository Data Engine |
|---|---|---|
| **Natural defect prevalence** | `17.58%` SZZ-sampled (`10–19×` above natural rates) | Preserves true continuous commit streams (`~0.5%–3%` base rate) |
| **Benign / refactoring PRs** | Minimized bug patches only; no PR reviews/CI metadata | Real PRs, comments, code reviews, CI outcomes, benign edits |
| **Joint bug + test + flakiness data** | **Disjoint datasets** (requires `[SIMULATED JOINT]`) | Potentially links commits, PRs, real CI check runs, and rerun outcomes *(where public CI logs exist)* |
| **Repo diversity & scale** | 5 small-to-medium Apache/Joda repos (`EXP-R/P`) | Diverse Maven/Gradle Java repos with separate train / val / unseen-test repos |
| **Generalization testing** | Weak power on `4/5` per-project splits (`1–3` test positives) | Supports multi-repo temporal + held-out evaluation |
| **Trade-off / cost** | Fast, curated, reproducible citations | Higher complexity, noisy labels, GitHub API limits, build-reproducibility & security risks |

**Key strategic rule:** Existing benchmarks stay frozen as reproducible reference baselines. The Repository Data Engine **supplements** them — it never overwrites or retroactively modifies `EXP-Q/R/P`.

---

## 2. Strict Separation of Two Core Capabilities

```mermaid
flowchart LR
    subgraph A["Capability A: Learning From Repositories (Offline Dataset Pipeline)"]
        G1["Pinned Git Repos + GitHub API (Auth)"] --> E1["Commit/Issue/PR/CI Extractors"]
        E1 --> L1["Provenance-Tagged Labeler (SZZ / Issue / PR)"]
        L1 --> V1["Versioned Read-Only Dataset Snapshots"]
        V1 --> M1["Model Training & Held-Out Evaluation"]
    end

    subgraph B["Capability B: Analysing Unseen Repositories (Product Inference)"]
        U1["User GitHub URL / Local Path"] --> S1["Safe Shallow/Mirror Acquisition (No Build Exec)"]
        S1 --> P1["repository_analyzer + architecture_intelligence"]
        P1 --> R1["Impact, 3 Distinct Risks, Prioritised Tests, Plan-vs-Diff"]
        M1 -. "Frozen Trained Models (Optional)" .-> R1
    end
```

- **Capability A** builds offline, versioned, provenance-tagged research datasets with explicit train/val/test repo splits and defect labels.
- **Capability B** analyses *any* unseen Java GitHub URL **without assuming training labels, issue links, or prior CI logs exist** (`missing_inputs` disclosed honestly!). It uses deterministic parsing/architecture intelligence plus optional frozen pre-trained models trained under Capability A.

---

## 3. Module Placement & Alternatives Considered

### Option 1 — Extend `benchmark/` with a GitHub adapter
- *Pros:* Zero new top-level directory.
- *Cons:* Blurs curated academic benchmarks (`defects4j`, `flakeflagger`) with live GitHub acquisition, API rate-limit handling, security sandboxing, and reusable product ingestion needed by Capability B.

### Option 2 — Dedicated `repository_data_engine/` package (**Recommended**)
- *Pros:* Clean single boundary shared by offline research datasets and future unseen-repo product ingestion; reuses `repository_analyzer/` and `architecture_intelligence/` directly (zero duplicated AST/graph code); keeps `benchmark/` frozen for curated third-party benchmarks.
- *Cons:* One extra top-level module (minor).

**Proposed internal layout (create incrementally — zero empty stubs!):**
```text
repository_data_engine/
├── acquisition/        # Repo pinning, shallow/bare mirror, GitHub REST/GraphQL client + cache
├── metadata/           # Commits, diffs (--numstat), issues, PRs, reviews, CI check-run metadata
├── labeling/           # Multi-method defect/fix linkers with explicit confidence & provenance
├── features/           # Point-in-time feature assembly (< commit_ts & < label_available_ts)
├── quality/            # Repo eligibility filter, data-quality report, snapshot manifest/hash
└── tests/              # Offline mock-API + temp-Git-repo leakage/security unit tests
```
*(Source parsing, `field_type_map`, `class_graph`, `method_call_graph`, and metrics are **imported directly** from `repository_analyzer/` and `architecture_intelligence/` — NOT duplicated.)*

---

## 4. Data Schemas & Mandatory Provenance

Every exported Parquet/SQLite table carries an immutable `snapshot_id`, `repo_id`, `repo_license`, `extraction_tool_version`, and `extracted_at_utc`.

| Table | Primary Key | Key Fields | Provenance / Uncertainty Fields |
|---|---|---|---|
| `repo_registry` | `repo_id` | `github_url`, `pinned_sha`, `default_branch`, `build_tool` (`maven`/`gradle`), `license_spdx`, `split_role` (`train`/`val`/`test_unseen`/`inference_only`) | `eligibility_status`, `eligibility_reasons`, `ci_access_level` |
| `commit_events` | `(repo_id, sha)` | `parent_sha`, `committed_ts`, `author_hash` (pseudonymized), `is_merge`, `is_bulk`, `--numstat` counts, `touched_files_json` | `diff_truncated` (`false` guaranteed via `--numstat`), `is_formatting_only` |
| `issue_pr_links` | `(repo_id, pr_or_issue_id, sha)` | `kind` (`issue`/`pr`), `state`, `created_ts`, `closed_ts`, `labels_json`, `linked_shas` | `link_method` (`explicit_closes_ref`/`pr_merge`/`heuristic_text`), `link_confidence` |
| `code_snapshots` | `(repo_id, sha, file_path)` | Pre-commit (`parent_sha`) AST summary, `Ca`/`Ce`/`instability`/`pagerank`/`complexity` | `provenance` (`syntax_direct`/`inferred_heuristic`), `parse_errors` |
| `test_outcomes` | `(repo_id, run_id, test_id)` | `sha`, `started_ts`, `duration_seconds`, `status`, `rerun_attempt`, `ci_workflow` | `is_ci_observed` (`true`/`false`), `log_retention_status` (`available`/`expired`) |
| `defect_labels` | `(repo_id, commit_sha, bug_fix_sha)` | `is_buggy_candidate`, `fix_committed_ts`, **`label_available_ts`** | **`label_method`** (`bszz_v2`/`ma_szz`/`issue_confirmed`/`revert_commit`), `confidence_tier` (`high`/`medium`/`low`), `confound_flags` (`bulk_commit`, `rename_only`, `whitespace`) |

> **Epistemic Guardrails:**
> - A **bug-fixing commit** does **not** automatically identify the true bug-introducing commit (SZZ yields *candidates* with false positives/negatives).
> - A commit editing multiple files together does **not** prove structural dependency (co-change remains strictly separate from `class_graph`).
> - Author emails/names are SHA-256 hashed with a per-snapshot salt in research exports.

---

## 5. Candidate Java Repositories (Verified Static Facts Only — NOT Downloaded)

| Candidate Repo | License *(verified)* | Build / Primary Lang | Suitability Assessment | Unverified Risks *(must check before inclusion)* |
|---|---|---|---|---|
| `apache/commons-lang` | Apache-2.0 | Maven / Java | Excellent baseline (already in Defects4J; clean unit tests) | Overlap with `EXP-R/P` (`must NOT be in unseen test split!`) |
| `apache/commons-io` | Apache-2.0 | Maven / Java | Strong medium-sized utility library; fast tests | Issue/PR linkage density, CI log retention |
| `google/gson` | Apache-2.0 | Maven / Java | Popular, compact, real PR history | Exact Java version / test runtime / flake count |
| `jhy/jsoup` | MIT | Maven / Java | Compact, self-contained HTML parser, clean history | Exact commit count, CI log accessibility |
| `FasterXML/jackson-core` | Apache-2.0 | Maven / Java | High-value real library, strong modularity | Branching model & PR-link density |
| `google/guava` | Apache-2.0 | Maven / Java | Large, mature, rich dependency graph | Very large repo size / slow build & clone times; multi-module |
| `junit-team/junit5` | EPL-2.0 | Gradle / Java | Modern Java & testing ecosystem benchmark | Gradle multi-project complexity; check EPL-2.0 redistrib rules |
| `square/okhttp` | Apache-2.0 | Gradle / **Kotlin + Java** | **Caution / Likely defer:** rewritten in Kotlin starting v4.0 | Mostly Kotlin post-4.0 — incompatible with Java-only AST (`D-002`)! |
| `spring-projects/spring-framework` | Apache-2.0 | Gradle / Java | **Caution / Defer to later phase:** iconic enterprise codebase | Massive clone/build/graph scale; risky on constrained disk/CI |

**Recommended initial target (when approved):** **5–8 pure-Java Maven repositories** (small-to-medium first, e.g., `commons-io`, `gson`, `jsoup`, `jackson-core`, plus existing `commons-lang` strictly in `train`/`baseline-comparison` — **never** leaking Defects4J repos into `unseen_test`!). Keep `guava` and `spring-framework` for a later Colab/cloud phase; defer `okhttp` until multi-language Kotlin support enters scope.

---

## 6. Eligibility Filtering, Pipeline & Split Strategy

1. **Repository Eligibility Gates:** permissive SPDX license (`Apache-2.0`, `MIT`, `BSD`, `EPL-2.0` metadata-only); `≥ 70%` Java source files; `≥ 200` non-merge commits over `≥ 2` years; identifiable test suite (`src/test/`); `< 10%` parse-error rate; explicit `ci_access_level` recorded.
2. **Processing Pipeline:**
   1. Pinned bare clone (read-only snapshot, immutable SHA).
   2. Untruncated `git log --numstat` + streaming hunk extraction (zero 50k truncation!).
   3. Authenticated GitHub REST/GraphQL metadata pull (with disk cache, exponential backoff, `X-RateLimit-Remaining` tracking — **verified limits:** `60 req/hr` unauthenticated, `5,000 req/hr` authenticated; note GitHub Actions log retention expires typically after `90` days!).
   4. Static-only `repository_analyzer` + `architecture_intelligence` on `parent_sha` (zero untrusted code execution!).
   5. Separate multi-method labeler (issue-linked fixes, revert commits, filtered SZZ v2 with churn-confound flags).
   6. Point-in-time feature assembly strictly enforcing `history_ts < commit_ts` and `label_available_ts < commit_ts`.
   7. Automated dataset quality report (class imbalance, missingness, bulk-commit share, label-agreement matrix between methods, SHA-256 manifest).
3. **Train / Val / Unseen-Test Split:**
   - **Repo-level separation:** Entire repositories locked into `train`, `val`, or `test_unseen` (`commons-lang` and other Defects4J repos can **never** sit in `test_unseen` when evaluating models trained on Defects4J).
   - **Temporal evaluation inside each repo:** Strict `max(train_ts) < min(test_ts)` with verification-latency lag buffer.
   - **Per-project macro reporting mandatory:** Prevents large repos (`guava`, `commons-lang`) from dominating metrics.

---

## 7. Storage, Security & Licensing Constraints

- **Local disk constraint (`3.14 GB` free on `C:`):** Raw bare clones + parquet feature tables for 5–10 repos can easily consume `1–10+ GB` (plus Maven `~/.m2` caches `1–5 GB` if builds run!). **All bulk ingestion & optional builds must run in Google Colab / external drive / CI artifacts**, committing **only** compact schema/manifest JSONs to Git.
- **Security (CRITICAL for untrusted GitHub URLs):**
  - **Default = static-only analysis (ZERO arbitrary code execution!).** Parsing Java with `tree-sitter-java` and reading Git objects never executes untrusted code.
  - Optional Maven/Gradle execution (to obtain JaCoCo/Surefire timings for Capability A) **MUST** run only in isolated, disposable, network-restricted containers/VMs (e.g., ephemeral sandbox/Colab) with CPU/RAM/time caps and **no secrets or GitHub write tokens mounted**.
  - Sanitize Git URLs (allow `https://github.com/<owner>/<repo>` only — block `file://`, local paths in web API, shell metacharacters, zip-slip archives).
- **Licensing & Privacy:** Respect upstream repository licenses (store metadata/derived features rather than redistributing third-party source trees); respect GitHub ToS and API rate limits; hash author identities; never commit tokens (`.env` stays ignored).

---

## 8. Complexity Estimate & Phased Sequence (First vs. Deferred)

| Phase | Scope | Complexity | When |
|---|---|---|---|
| **Phase 1 (Metadata & Static MVP)** | `repo_registry`, eligibility filter, pinned bare clone (static-only!), `--numstat` + `parent_sha` AST/architecture features, manifest + quality report, mock-API tests. **Zero builds, zero API crawler.** | Low–Medium (~1–2 sessions) | First, once approved (after `T-023`) |
| **Phase 2 (Issue/PR Metadata + Multi-Method Labels)** | Cached authenticated GitHub REST client (`5,000 req/hr`), explicit `Closes #N` / PR / revert linkers, SZZ v2 comparison & `label_available_ts` tracking, 5–8 pure-Java Maven repos on Colab/external disk. | Medium (~2–3 sessions) | After Phase 1 verified |
| **Phase 3 (Unseen-Repo URL Inference Path)** | Thin Capability-B adapter feeding a shallow static clone directly into `repository_analyzer` + `architecture_intelligence` + frozen models (with explicit `missing_inputs`, no training labels assumed). | Low (~1 session) | Alongside `T-022`/`T-024` |
| **Deferred** | Sandboxed CI/Maven/Gradle execution + JaCoCo/Surefire harvesting; GitHub Actions real-time log ingestion; Kotlin/multi-language repos (`okhttp`); massive monorepos (`spring-framework`, `guava`); continuous crawler/scheduler. | High | Post-MVP |

---
**Approval Required:** Do **not** download repositories, add dependencies, or create `repository_data_engine/` until this proposal is reviewed and approved.
