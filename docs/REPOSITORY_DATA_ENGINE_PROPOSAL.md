# Architectural Proposal — Real GitHub Repository Data Engine

> **Status:** **REVISED PROPOSAL — AWAITING REVIEW (ARCHITECTURE APPROVED IN PRINCIPLE; NO DOWNLOADS, NO NEW DEPS, NO IMPLEMENTATION)**  
> **Date:** 2026-12-23  
> **Approved Module Boundaries:** `repository_analyzer/` (source-code analysis), `architecture_intelligence/` (architecture & dependency intelligence), `benchmark/` (curated third-party benchmarks), and proposed `repository_data_engine/` (acquisition, metadata, historical labels, data quality, reproducible dataset construction).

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
| `defect_labels` | `(repo_id, commit_sha, bug_fix_sha)` | `is_buggy_candidate`, `fix_committed_ts`, **`label_available_ts`** | **`label_method`** (`bszz_v2`/`ma_szz`/`issue_confirmed`/`revert_commit`), `confidence_tier` (`high`/`medium`/`low` — **never treated as equal weight!**), `confound_flags` (`bulk_commit`, `rename_only`, `whitespace`), `evidence_note` |

> **Epistemic & Structural Guardrails:**
> - **Label provenance is preserved, not flattened:** An explicit `revert_commit` or `issue_confirmed` regression link is distinct from an inferred `bszz_v2` blame candidate; models and ablations must be able to filter/weight by `confidence_tier` and `label_method` rather than treating all bug-fix links as equally reliable.
> - **A bug-fixing commit does NOT automatically identify the true bug-introducing commit** (SZZ yields *candidates* with false positives and false negatives).
> - **Direct source-code dependencies ≠ historical co-change relationships:** Structural imports/calls/contracts live solely in `architecture_intelligence.class_graph` / `method_call_graph`; multi-file commit co-changes live solely in `co_change_graph` (`provenance="historical_cochange"`). A commit touching two files together never proves a dependency between them.
> - **Author pseudonymization & retained metadata privacy:** Raw author names and email addresses are **never** written to research Parquet exports or committed manifests. Each snapshot computes a salted SHA-256 `author_hash` (salt stored outside Git and rotated per snapshot unless longitudinal linking inside one snapshot is required). Only `author_hash`, UTC timestamps, commit SHA, diff counts, public issue/PR numbers/labels, and derived code/graph metrics are retained — **no** raw PR comment text or personal profile fields are scraped by default.

---

## 5. Initial Cohort — Honest 4 Primary Candidates (NOT Padded to 5–8)

*(Licenses and build systems below are **verified** from public repository docs; actual **dataset suitability** — commit counts, test reliability, CI log retention, issue/PR linkage density, and label quality — is **NOT YET VERIFIED** and must pass Section 6 eligibility gates before inclusion.)*

### A. Proposed Initial Cohort (`4` Primary Pure-Java Maven Repositories — Zero Padding!)

| Candidate Repo | License *(verified)* | Build / Lang *(verified)* | Why Selected | Split Constraint / Contamination Guard | Dataset Suitability *(NOT yet verified)* |
|---|---|---|---|---|---|
| **`apache/commons-io`** | Apache-2.0 | Maven / Java | Mature, self-contained I/O utility library; clean modular API & unit tests; distinct from Defects4J 5-project subset | Eligible for **`test_unseen`** (no Defects4J 5-project overlap!) | Commit count, issue/PR linkage, CI log retention, flake count |
| **`google/gson`** | Apache-2.0 | Maven / Java | Compact, widely used JSON serialization library; rich real PR review history | Eligible for **`test_unseen`** (check separately against full Defects4J `Gson` — **flag contamination if evaluating against full-17 D4J models!**) | Commit count, JDK version, test runtime, CI log retention |
| **`jhy/jsoup`** | MIT | Maven / Java | Compact, self-contained HTML parser; fast builds & clear bug-fix history | **Flag contamination** if paired with full-17 Defects4J `Jsoup` | Commit count, issue/PR linkage, CI log retention |
| **`FasterXML/jackson-core`** | Apache-2.0 | Maven / Java | Core streaming JSON parser; strong package modularity & real bug history | **Flag contamination** if paired with full-17 Defects4J `JacksonCore` | Branching model, PR linkage, JDK version, CI log retention |

### B. Baseline Reference (Training / Comparison ONLY — NEVER `test_unseen`!)

| Repo | License *(verified)* | Build / Lang *(verified)* | Contamination Rule |
|---|---|---|---|
| **`apache/commons-lang`** | Apache-2.0 | Maven / Java | **STRICT CONTAMINATION GUARD:** `commons-lang` comprises **`42.6%`** (`60/141`) of our Defects4J `EXP-P` evaluation bugs and **`38.8%`** (`439/1,132`) of `EXP-R` SZZ v2 commits! It may be used **only** for pipeline sanity checks, baseline continuity, or `train` — **NEVER** placed in `test_unseen` when evaluating models trained on Defects4J! |

*(Same strict rule applies to `gson`, `jsoup`, and `jackson-core` whenever comparing against any model trained on full-17 Defects4J metadata: record `d4j_overlap_flag` explicitly in `repo_registry` so zero silent contamination can happen!)*

### C. Deferred / Excluded Candidates (Evaluated Honestly — NOT Included in Initial Cohort)

| Candidate Repo | License *(verified)* | Build / Lang *(verified)* | Reason Deferred / Excluded |
|---|---|---|---|
| `google/guava` | Apache-2.0 | Maven / Java | Large multi-module repo; high clone/build/graph cost — defer to Colab/cloud phase |
| `junit-team/junit5` | EPL-2.0 | Gradle / Java | Multi-project Gradle complexity; check EPL-2.0 handling — defer past Maven MVP |
| `spring-projects/spring-framework` | Apache-2.0 | Gradle / Java | Massive enterprise monorepo; unsuitable for local disk (`3.14 GB` free) & initial MVP |
| `square/okhttp` | Apache-2.0 | Gradle / **Kotlin + Java** | Rewritten in Kotlin since v4.0 — incompatible with Java-only AST (`D-002`) |

**Honest Cohort Summary:** Rather than padding with uninspected repositories to hit an arbitrary "5–8" target, **start with these `4` primary pure-Java Maven repositories** (plus `commons-lang` strictly labeled `train_or_baseline_only`). Expand later *only* when additional candidates pass the Section 6 eligibility gates directly.

---

## 6. Minimum Eligibility Requirements, Pipeline & Split Strategy

1. **Explicit Minimum Eligibility Gates (ALL Required Before Promoting a Repo From Candidate → Active):**
   - **License:** Permissive SPDX (`Apache-2.0`, `MIT`, `BSD-2/3-Clause`, or `EPL-2.0` metadata-only with documented redistribution check).
   - **Language & Parser Quality:** `≥ 70%` `.java` source files; `< 10%` `tree-sitter-java` parse-error rate on sampled HEAD + historical trees.
   - **Commit History:** `≥ 200` non-merge, non-empty commits spanning `≥ 2` continuous years (enough temporal span for strict `70/30` chrono splits with `≥ 20` test-window commits).
   - **Test Availability:** Identifiable test directory (`src/test/`) with `≥ 20` discoverable Java test classes.
   - **Reproducible Versions:** Clean Git tag/release history + pinned immutable `pinned_sha` + documented JDK/Maven version requirements (even if builds are deferred to sandboxed execution).
   - **Trustworthy Labels (Capability A only):** At least `≥ 30` bug-fix links verifiable via explicit issue/PR references (`Closes #N` / `Fixes #N` / revert commits) OR audited SZZ v2 candidates with `< 50%` bulk-commit share — recording `label_method` and `confidence_tier` explicitly. (Capability B unseen-repo analysis does **not** require defect labels!)
   - **Contamination Audit:** Explicit `d4j_overlap_flag` checked against all 17 Defects4J projects before assigning `split_role`.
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

