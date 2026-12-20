# AGENTS.md — CodeGuard AI Universal Development & Research Rules

> **Scope:** Applies to every human contributor and AI coding/research agent working in `codeguard-ai/`. Read this file, [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [docs/HANDOFF.md](docs/HANDOFF.md), and [docs/DECISION_LOG.md](docs/DECISION_LOG.md) before starting any substantial task.

---

## 1. Product Identity & Architectural Boundary

**CodeGuard AI** is **An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform** targeting Java repositories first.

It is **NOT**: a generic chatbot, a thin LLM wrapper, a RAG demo, a vanity metrics dashboard, or merely a filename-based test picker.

### Mandatory Two-Layer Rule (`D-007`)
1. **Engineering Intelligence Layer (Source of Truth — Deterministic / Validated ML):**
   - `repository_analyzer/`, `architecture_intelligence/`, `change_planner/`, `ml/`, `benchmark/`.
   - Must function **100% independently of any external LLM API**.
   - Every file recommendation, edge, metric, risk score, and test priority must come from actual source ASTs, dependency graphs, Git history, coverage/execution logs, or validated ML models.
2. **Optional LLM Assistance Layer (Explanation & Query Translation Only):**
   - Consumes structured, traceable JSON from the Engineering Intelligence Layer.
   - Translates natural-language requests into structured queries and explains findings/uncertainty in plain English.
   - **Never** invent files, methods, dependencies, tests, historical commits, or risk scores.

---

## 2. Core Engineering Rules

- **Think before coding:** Inspect existing code and tests first. Present alternatives and rationale before major architectural, dependency, scope, dataset, or methodology changes; obtain Project Owner approval.
- **Modular & lean (`D-005`, `D-006`):** Keep modules focused (`repository_analyzer/` → `architecture_intelligence/` → `change_planner/` & `ml/` → `backend/` → `frontend/`). Avoid empty stubs, unnecessary abstractions, microservices, GNNs, or premature multi-language support.
- **Persistence portability (`D-006`):** Local MVP uses SQLite; keep repository/storage interfaces clean and backend-agnostic so PostgreSQL can replace SQLite later without rewriting domain logic.
- **Disk & OneDrive discipline (`D-001`, `D-004`):** Keep `.venv` and `DATA_DIR` **outside OneDrive** (`%LOCALAPPDATA%\codeguard-ai\`). Local `C:` free space is tight (`~4.57 GB`); offload heavy Java 11 / Defects4J execution to Google Colab and never commit raw datasets, secrets, or large artifacts.
- **Git safety:** Never use destructive Git commands, never rewrite user work, never force-push or publish remotes without explicit approval, and commit only at meaningful verified milestones.
- **Verification before claims:** Never claim a task is `COMPLETED`, a test passes, or an implementation works without actually running the check and observing its output.

---

## 3. Epistemic Honesty & Research Integrity Rules (`D-003`, `D-008`)

- **Probabilistic, never absolute:** A high-risk component is *not* guaranteed defective. A failed test is *not* automatically a regression. An inconsistent test is a *flaky-test candidate*, not confirmed flaky. Recommendations are grounded decision support under uncertainty.
- **Strict leakage prevention:**
  - Enforced chronological cutoffs (`t < committed_ts`) for change features.
  - Account for **verification latency** (`fixed_timestamp < committed_ts`) before counting historical defects.
  - Strict `GroupKFold` / project-held-out validation for snapshot datasets (e.g., FlakeFlagger).
  - Never feed future fix patches (`minimized_patch`) into pre-change risk predictors or mix static-only heuristics against coverage-enabled ML models without separate apples-to-apples tables.
- **Dataset integrity:** Never merge Defects4J, FlakeFlagger, IDoFT, or BugSwarm row-for-row as real joint observations. Label every semi-synthetic joint run **`[SIMULATED JOINT]`** explicitly.
- **Preservation & honest reporting:** Never erase failed, inconclusive, or superseded preliminary runs (`EXP-R-001`, `EXP-P-001`). Do not force statistical significance claims when sample sizes do not support them; report paired tests (e.g., Wilcoxon), confidence intervals, effect sizes, and limitations.
- **Distinguish relationship types & provenance:** Never mix structural dependencies (`syntax_direct`), heuristic call guesses (`inferred_heuristic`), wildcard imports (`package_wildcard`), and Git `co_change` edges as interchangeable facts.
- **Separate the three risk concepts:** Keep **Component Risk**, **Change Risk**, and **Propagation Risk** distinct—do not collapse them into one unexplained score.

---

## 4. Communication & Documentation Contract

- Explain unfamiliar concepts in clear, beginner-friendly language with concrete small examples and honest trade-offs.
- Challenge weak ideas politely rather than blindly agreeing.
- Keep `docs/PROJECT_STATUS.md`, `docs/HANDOFF.md`, `docs/TASKS.md`, `docs/DECISION_LOG.md`, `docs/ISSUES.md`, `docs/EXPERIMENT_LOG.md`, `docs/EVALUATION_RESULTS.md`, and `docs/PROGRESS_LOG.md` synchronized with verified code/experiment state.
- End every meaningful work session with: **Completed**, **Files changed**, **Decisions**, **Verification**, **Pending**, and **Next action**.

