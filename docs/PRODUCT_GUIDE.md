# CodeGuard AI — Product & Technical Guide

Reference documentation for the deterministic Java change-impact product (`change_planner/` + `backend/`). For project overview, quick start, and example output, see the root [README.md](../README.md).

---

## 1. Architecture Overview

CodeGuard AI keeps analysis logic in reusable Python packages and keeps the web server thin:

```text
repository_analyzer/
  └─ parse_java_source(raw, file_path)       -> JavaFileInfo (AST classes, methods, calls, fields)

architecture_intelligence/
  ├─ build_architecture_graph(...)           -> ArchitectureGraph
  │    ├─ class_graph (DiGraph)              # structural + call edges tagged with provenance
  │    ├─ method_call_graph (DiGraph)        # overload-safe signature call edges
  │    ├─ package_graph (DiGraph)            # production package dependencies
  │    ├─ co_change_graph (Graph)            # separate Git co-change graph (never merged)
  │    └─ test_to_prod_edges                 # (test_cls, prod_cls, provenance)
  ├─ compute_component_metrics(...)          -> dict[str, ComponentMetrics]
  ├─ analyze_change_impact(...)              -> ChangeImpactReport (called twice: syntax-only & all)
  └─ estimate_{component,propagation}_risk() -> baseline structural risk proxies

change_planner/
  ├─ repo_service.py                         -> analyze_repository() (scanning, warnings, Git check)
  ├─ matcher.py                              -> match_planned_change() (deterministic + ambiguity check)
  ├─ planner.py                              -> plan_change_impact() (reuses ml.test_ranking.two_stage)
  ├─ report.py                               -> plan_to_dict(), render_markdown_report()
  └─ __main__.py                             -> python -m change_planner CLI

backend/
  ├─ zip_safety.py                           -> safe_extract_zip() (limits, traversal, symlink guards)
  ├─ app.py                                  -> FastAPI routes + in-memory LRU _SessionStore (max 5)
  ├─ __main__.py                             -> python -m backend (default 127.0.0.1:8000)
  └─ static/{index.html,styles.css,app.js}   -> zero-framework browser UI + layered SVG graph
```

### Ignored directories during scanning

`repo_service.py` skips symlinks and these directories deterministically:
`.git`, `.gradle`, `.idea`, `.mvn`, `.vscode`, `__pycache__`, `build`, `dist`, `node_modules`, `out`, `target`.

---

## 2. End-to-End Workflow & Evidence Rules

1. **Repository load:** Parse `.java` files via `tree-sitter-java` (UTF-8 with fallback decoding; syntax errors and unreadable files are recorded as warnings rather than silently dropped). Source-root paths classify `src/test/` (and `src/integrationTest/`) classes as tests and prevent `src/main/` classes from being misclassified by name suffix alone; non-standard layouts fall back to `@Test`/`TestCase`/suffix rules. Nested classes receive compilation-unit `imports`/`imports_static` edges only when they actually reference those types or static members. `instantiates` tracks genuine `new` expressions only; generic type arguments emit `generic_type`, interface `extends_interfaces` emit `extends`, and an isolated Spring allow-list (`repository_analyzer/framework_refs.py`) emits `test_annotation` edges from compile-time class literals (ignoring `exclude*` attributes and unrelated annotations). Mine Git co-change only if the directory is a Git repository.
2. **Target matching:** Tokenize the planned-change string, match exact class/method names (constructors excluded from bare method-name matches) and class/package tokens, and down-weight test classes unless test changes are requested. Default ambiguity thresholds in `plan_change_impact()`: `min_confidence=0.60`, `ambiguity_margin=0.12`.
3. **Dual impact traversal:** Run `analyze_change_impact()` twice—once with `include_inferred=False` (`syntax_direct` only) and once with `include_inferred=<requested>`—with `include_wildcard=False`. Test nodes are recorded as candidate tests but never act as intermediate bridges during reverse-impact traversal into production classes. Historical co-change stays in a separate list (`historical_co_change`) and is excluded from `estimate_propagation_risk(include_co_change_signal=False)`.
4. **Test recommendation:** Build `CandidateArchRecord` entries using static graph distance and `ml.test_ranking.two_stage.rank_two_stage(coverage_mode="none", stage2_mode="ordinary", tie_break="duration")`. For every `syntax_direct` recommendation, `planner.py` reads the evidence path and distance from the **syntax-only graph** so an inferred shortcut can never be mislabeled as a direct syntax edge. Tied `(tier, effective_dist)` groups in static mode are ordered deterministically by: (1) direct `test_annotation` link to an impacted prod class, (2) impacted-class mirror, (3) same package, (4) case-insensitive class name—disclosed explicitly as a deterministic tie-break, not a probability of catching bugs.
5. **Reporting:** Render Markdown (`## 1`–`## 7`, always disclosing missing inputs and the non-guarantee caveat) or JSON via `plan_to_dict()`.

---

## 3. CLI Usage (`python -m change_planner`)

```text
python -m change_planner <repo_path> --change "<description>" [options]
```

| Flag | Default | Description |
|---|---|---|
| `repo_path` | *(required)* | Local path to a Java repository directory. |
| `--change` | *(required)* | Plain-English description of the planned change. |
| `--target` | `None` | Explicit qualified class name override (repeatable). Bypasses ambiguity refusal. |
| `--max-hops` | `2` | Maximum reverse-dependency traversal depth (`>= 0`). |
| `--no-inferred` | `False` | Exclude `inferred_heuristic` links from impact and test recommendations. |
| `--format` | `markdown` | Output format: `markdown` or `json`. |
| `--output` | stdout | Optional file path to save the rendered report (creates parent dirs). |

**Exit codes:**
- `0` — `analysis_status == "complete"`
- `1` — repository path error (missing path, not a directory, or no `.java` files)
- `2` — `needs_clarification` (ambiguous query) or `unresolved_targets`

---

## 4. HTTP API Reference (`backend/app.py`)

Server defaults to `127.0.0.1:8000` with no wildcard CORS (`*`). Sessions live in memory (`MAX_SESSIONS = 5`, LRU eviction deletes extracted ZIP temp dirs automatically).

| Method & Path | Request | Success Response | Error Codes |
|---|---|---|---|
| `GET /` | — | `index.html` browser UI | `500` if static files missing |
| `GET /api/health` | — | `{"status":"ok","version":"0.1.0","mode":"deterministic_offline"}` | — |
| `POST /api/analyze/path` | JSON `{repo_path, max_files=2000 (1..5000), include_wildcard_imports=false}` | `session_id`, metadata, `summary`, `warnings`, `parse_error_files`, `classes`, `graph` | `400` invalid/empty repo, `404` missing path |
| `POST /api/analyze/upload` | Multipart `file` (`.zip`) | Same payload as `/api/analyze/path` (single top-level archive folder unwrapped) | `400` bad ZIP / traversal / symlink / non-Java, `413` limit exceeded |
| `GET /api/sessions/{id}/graph` | — | `{nodes, edges, co_change_edges}` (wildcard edges omitted) | `404` expired/unknown session |
| `POST /api/sessions/{id}/plan` | JSON `{change (1..2000 chars), target_classes?, max_hops=2 (0..6), include_inferred=true}` | `plan_to_dict()` payload + `markdown_report` | `400` empty change, `404` unknown session |
| `POST /api/sessions/{id}/report` | Same as `/plan` + `format: "markdown" \| "json"` | File download (`Content-Disposition: attachment; filename="codeguard-<repo>-report.{md\|json}"`) | `400`, `404` |

### ZIP upload safety limits (`backend/zip_safety.py`)

- Compressed upload cap: **`20 MB`** (`MAX_UPLOAD_BYTES`)
- Extracted total cap: **`60 MB`** (`MAX_UNCOMPRESSED_BYTES`, enforced both on header totals **and** while streaming chunks to defeat spoofed headers)
- Entry count cap: **`1,500`** (`MAX_ZIP_ENTRIES`)
- Single-file extracted cap: **`10 MB`** (`MAX_SINGLE_FILE_BYTES`)
- Path validation rejects null bytes, absolute paths, Windows drive prefixes (`C:\...`), `..` segments, directory-only archives, and POSIX symlinks (`stat.S_IFLNK`).

---

## 5. Testing & Verification

```powershell
# Complete Python test suite (unit, architecture, CLI, API, demo, edge cases & prior research tests)
pytest -q

# Focused product tests only (faster)
pytest change_planner/tests backend/tests -q

# JavaScript syntax check for the browser UI
node --check backend/static/app.js
```

Note: `pytest` emits two upstream deprecation warnings from `fastapi` (`opentelemetry._logs`) and `starlette` (`httpx` → `httpx2`).

---

## 6. Known Limitations & Future Improvements

**Current limitations:**
- Static-only analysis (no compilation, runtime coverage, test timings, or CI flakiness logs).
- Java-only (`tree-sitter-java`); reflection, DI wiring, annotations/AOP, and dynamic dispatch are not resolved.
- Non-Git directories produce no co-change evidence; `demo/sample_java_app` intentionally omits `.git`.
- In-memory sessions reset on server restart (`MAX_SESSIONS = 5`).
- Automated Chrome MCP verification could not execute the native browser file picker (`upload_file` root restriction); `/api/analyze/upload` is verified via `FastAPI TestClient`.
- SVG graph caps display at `40` classes and can feel dense on high-edge packages.

**Sensible future improvements (out of M1–M4 scope):**
- Optional SQLite persistence for saved analyses and plan-vs-diff comparison against `git diff`.
- Optional ingestion of Surefire XML durations and JaCoCo coverage reports to enrich risk/test ranking without leaving deterministic mode.
- Rendered HTML Markdown preview (with strict sanitization) and SVG pan/zoom or package collapsing.
- Optional pluggable LLM explanation layer strictly consuming structured JSON outputs (never substituting for static graph analysis).

