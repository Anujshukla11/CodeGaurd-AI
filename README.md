# CodeGuard AI

**Deterministic Java Repository Analysis, Change-Impact Analysis, and Test Recommendations**

CodeGuard AI helps developers understand what a planned Java code change can affect **before editing code**—without requiring an LLM API key, cloud account, or build execution. Given a Java repository and a plain-English change request, it traces real AST-derived dependencies, keeps evidence tiers strictly separate, refuses to guess on ambiguous requests, recommends relevant tests with traceable dependency paths, and exports Markdown/JSON reports.

> **Scope note:** CodeGuard AI is a **static analysis** tool. It does **not** compile Java code, execute JUnit suites, collect runtime coverage, or guarantee the absence of regressions. See [Current Limitations](#current-limitations).

---

## The Problem It Solves

Modifying an unfamiliar or growing Java codebase introduces three everyday risks:

1. **Hidden blast radius:** Editing a service or interface can silently affect callers across packages.
2. **Guesswork in test selection:** Developers either skip relevant tests or run everything without knowing why a test matters.
3. **Unreliable explanations:** LLM-only assistants can hallucinate files, dependencies, or test links that do not exist in the repository.

CodeGuard AI addresses these problems with **deterministic, repository-grounded static analysis** where every finding links back to an actual class, file path, and dependency edge.

---

## How It Works

```mermaid
flowchart LR
    Repo["Java Repository\n(Local Folder or ZIP)"] --> Parse["repository_analyzer\n(tree-sitter-java AST)"]
    Parse --> Graph["architecture_intelligence\n(Layered Graph & Metrics)"]
    Query["Planned Change\n(Plain English)"] --> Match["change_planner.matcher\n(Deterministic Scoring)"]
    Graph --> Match
    Match -->|High-confidence target| Impact["Dual Impact Traversal\n(syntax_direct vs inferred)"]
    Match -->|Ambiguous| Clarify["Clarification Needed\n(Manual Target Override)"]
    Impact --> Tests["Two-Stage Test Ranking\n(ml.test_ranking.two_stage)"]
    Tests --> Out["CLI Report & Local Web UI\n(Markdown / JSON / SVG Graph)"]
```

Every recommendation keeps three evidence layers **strictly separated**:

- **`syntax_direct`:** Direct AST/syntax relationships (`imports`, `field_type`, `param_type`, `instantiates`, `implements`, `overrides`, `calls`).
- **`inferred_heuristic`:** Lower-confidence heuristic links shown separately for manual verification.
- **`historical_cochange`:** Git co-change coupling mined from commit history (when `.git` is present), never merged into structural code dependencies.

---

## Main Features

- **Repository understanding:** Scans `.java` files (skipping `.git`, `target`, `build`, `node_modules`, IDE/output folders), extracts classes, records, enums, methods, and coupling metrics (`Ca`, `Ce`, cyclomatic complexity proxy).
- **Planned-change matching with ambiguity refusal:** Ranks matching classes deterministically; returns **`needs_clarification`** with candidate scores and reasons when a request is ambiguous instead of guessing.
- **Traceable impact analysis:** Traces downstream dependents up to a configurable hop depth (`max_hops`), distinguishing direct dependents from multi-hop indirect dependents.
- **Evidence-backed test recommendations:** Reuses provenance-tiered ranking so every `syntax_direct` test recommendation traces strictly `syntax_direct` edges (never an inferred shortcut mislabeled as direct syntax).
- **Localhost web interface:** FastAPI + zero-framework HTML/CSS/JS UI with interactive layered SVG graph (package columns, curved Bézier edges, layer toggles, Node Details inspector) and safe ZIP upload guards.
- **Exportable reports:** Generates structured JSON and human-readable Markdown reports from both CLI and browser.
- **Offline by design:** Zero LLM calls, zero external API keys, localhost-only default binding (`127.0.0.1`).

---

## Architecture & Module Responsibilities

| Path | Responsibility |
|---|---|
| `repository_analyzer/` | `tree-sitter-java` AST parsing, field-receiver resolution, dependency graph extraction, and XML/Git helpers. |
| `architecture_intelligence/` | Layered `ArchitectureGraph`, production coupling metrics (`Ca`, `Ce`, PageRank proxy), hop-based impact BFS, and separate component/propagation risk proxies. |
| `change_planner/` | End-to-end static analyzer, deterministic target matcher, impact/test orchestrator, Markdown/JSON formatters, and CLI (`python -m change_planner`). |
| `backend/` | Thin FastAPI server (`python -m backend`), defensive ZIP extraction (`zip_safety.py`), in-memory LRU sessions (max 5), and built-in HTML/CSS/JS frontend (`backend/static/`). |
| `ml/` | Reusable provenance-tiered test ranking (`ml/test_ranking/two_stage.py`) and structured explanation records (`ml/explainability/evidence.py`), alongside earlier research modules. |
| `demo/sample_java_app/` | Self-contained Maven-structured Java demo app (`10` production classes + `5` JUnit 5 tests, `33` class edges, no nested `.git/`). |
| `benchmark/`, `experiments/`, `scripts/` | Preserved historical empirical research artifacts (`EXP-P`, `EXP-Q`, `EXP-R`, `EXP-F-001`) separate from the core static product workflow. |

---

## Installation & Setup

**Requirements:** Python `>=3.10` (verified on Python `3.10.5`). No Node build step or Java compiler is required to run CodeGuard AI.

```powershell
# 1. Create and activate a virtual environment (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt
```

On macOS/Linux, activate with `source .venv/bin/activate` before `pip install -r requirements.txt`.

> Editable package install is optional; running `python -m change_planner`, `python -m backend`, or `pytest` from the repository root works directly.

---

## Usage

### 1. Run the CLI

Analyze a local Java repository and print a Markdown report:

```powershell
python -m change_planner demo/sample_java_app --change "Modify token verification in AuthService"
```

Save as JSON, expand hop depth, exclude inferred links, or override an ambiguous target:

```powershell
python -m change_planner demo/sample_java_app `
  --change "Update payment handling" `
  --target com.shop.payment.PaymentProcessor `
  --max-hops 3 `
  --no-inferred `
  --format json `
  --output report.json
```

See [docs/PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md) for all CLI flags and exit codes (`0` complete, `1` input error, `2` needs clarification / unresolved targets).

### 2. Launch the Web Application

```powershell
python -m backend --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser. Health check: `http://127.0.0.1:8000/api/health`.

### 3. Analyze a Java Repository in the Web UI

1. **Load repository:** Enter a local directory path **or** switch to **Upload ZIP Archive** (enforces 20 MB compressed / 60 MB extracted / 1,500-entry caps and rejects path traversal & symlinks).
2. **Inspect overview:** Review file/class/edge counts, warnings (e.g. non-Git repository), and the package-grouped SVG dependency graph.
3. **Describe a planned change:** Enter a natural-language description (e.g. `Modify token verification in AuthService`), set `Max hops`, and click **Analyze Impact**.
4. **Resolve ambiguity if prompted:** When a request is ambiguous (e.g. `Update payment handling`), select the intended class with **Use This Class**; the results banner marks it **Manual Target Selected**.
5. **Inspect & export:** Check separated tables (`Target`, `syntax_direct`, `inferred_heuristic`, `historical_cochange`, `Recommended Tests`), click any graph node for coupling/neighbor details, and download **Markdown** or **JSON** reports.

---

## Example Planned-Change Output (`demo/sample_java_app`)

Running `python -m change_planner demo/sample_java_app --change "Modify token verification in AuthService" --max-hops 2` produces:

- **Static summary:** `15` Java files, `10` production classes, `5` test classes, `33` class edges, `0` co-change edges (`git=False`).
- **Matched target (`0.98`, `high`):** `com.shop.auth.AuthService` — baseline structural risk proxy `0.44` (`Ca=1, Ce=2`, max cyclomatic complexity proxy `5`).
- **Direct syntax dependents (`syntax_direct`):**
  - `com.shop.auth.AuthController` (hop `1`, `direct_dependent`): `AuthService <-[calls/field_type/instantiates/param_type]- AuthController`
  - `com.shop.order.OrderService` (hop `2`, `indirect_dependent`): via `AuthController`
- **Recommended tests (`syntax_direct`):**
  1. `com.shop.auth.AuthControllerTest` (`AuthService <-[instantiates]- AuthControllerTest`)
  2. `com.shop.auth.AuthServiceTest` (`AuthService <-[calls/instantiates]- AuthServiceTest`)
  3. `com.shop.order.OrderServiceTest` (`AuthService <-[imports/instantiates]- OrderServiceTest`)
  - `2` other test classes had no static/naming link within `max_hops=2`.
- **Ambiguous query example (`Update payment handling`):** Stops with `status=needs_clarification`, tying `PaymentProcessor` (`0.62`) and `PaymentValidator` (`0.62`).

---

## Current Limitations

- **Static analysis only:** Does not execute Java builds, JUnit tests, JaCoCo coverage, Surefire timings, or flakiness history. Reflection, DI/Spring wiring, runtime configuration, and dynamic dispatch are invisible to static AST parsing.
- **No regression guarantee:** Passing recommended tests lowers risk on statically mapped components but never proves the absence of regressions.
- **Java-only:** Other JVM languages (e.g. Kotlin, Scala) are not analyzed; unsupported repos fail cleanly with an explicit error.
- **Git co-change requires `.git`:** Non-Git directories (including `demo/sample_java_app`) show a warning and leave co-change empty.
- **Graph display cap:** The SVG canvas renders up to the first `40` classes for readability and truncates very long node labels; large graphs can look dense before filtering.
- **Preview format:** In-browser Markdown preview shows raw Markdown inside a `<pre>` block rather than HTML-rendered Markdown.
- **Automated ZIP browser-upload check:** The native browser file-picker upload could not be driven through the automated Chrome MCP tool due to its workspace-root policy; `POST /api/analyze/upload` and ZIP security checks are verified via `FastAPI TestClient` and unit tests.
- **In-memory sessions:** The local web app keeps up to `5` sessions in memory (no database persistence).

---

## Documentation & Research Record

- **Technical reference (architecture, CLI flags, API contract, testing):** [docs/PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md)
- **Step-by-step recruiter/interviewer demo script:** [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- **Demo repository details:** [demo/sample_java_app/README.md](demo/sample_java_app/README.md)
- **Preserved research history & preliminary baselines:** [docs/EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md), [docs/ML_METHODOLOGY.md](docs/ML_METHODOLOGY.md), [docs/EXP_F_001_DESIGN.md](docs/EXP_F_001_DESIGN.md), [docs/EXPERIMENT_LOG.md](docs/EXPERIMENT_LOG.md)

## License

MIT License — see [LICENSE](LICENSE).
