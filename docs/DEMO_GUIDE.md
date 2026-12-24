# CodeGuard AI — Reproducible Demo Script (`demo/sample_java_app`)

A 5-minute walkthrough you can run live in front of recruiters, reviewers, or interviewers. Every output below uses the self-contained repository at `demo/sample_java_app` (`10` production classes + `5` JUnit 5 tests, `33` class edges, `0` parse errors, no nested `.git/`).

---

## Pre-Demo Setup (1 minute)

From the repository root (`codeguard-ai/`):

```powershell
# Activate environment and start the localhost web app
.\.venv\Scripts\Activate.ps1
python -m backend --host 127.0.0.1 --port 8000
```

Open **`http://127.0.0.1:8000`** in Chrome/Edge. Confirm the header shows **`No LLM / API Key Required`** and **`Localhost Only`**.

*(Optional CLI check beforehand:)*

```powershell
python -m change_planner demo/sample_java_app --change "Modify token verification in AuthService"
```

---

## Step-by-Step Live Walkthrough

### 1. Load the Demo Repository (~20s)
- On **Step 1 — Load Java Repository**, leave **Local Folder Path** selected.
- Paste the full path to `demo/sample_java_app` and click **Analyze Repository**.
- *(Optional ZIP demo: switch to **Upload ZIP Archive**, pick a zip of `demo/sample_java_app`, and click **Upload & Analyze** — note the 20 MB / 60 MB / 1,500-entry security guardrails.)*

**Talking point:** *“CodeGuard parses the Java AST directly with `tree-sitter-java` on localhost—no API keys, no uploaded source code leaving the machine, and no fake metrics.”*

### 2. Show Repository Overview & Dependency Graph (~30s)
- Point out the KPI strip: **`15` Java Files**, **`10` Production Classes**, **`5` Test Classes**, **`33` Class Edges**, **`0` Co-Change Edges**.
- Point out the **non-Git warning badge**: CodeGuard explicitly discloses when historical co-change cannot be mined instead of pretending there are no co-changes.
- Show the initial layered SVG graph grouped into package columns (`auth`, `model`, `order`, `payment`) plus the **Test** column on the right with curved edges.

### 3. Clear Planned-Change Analysis (~60s)
- Enter: **`Modify token verification in AuthService`**
- Leave **Max hops = `2`**, **Include inferred heuristic links** checked.
- Click **Analyze Impact**.
- Highlight:
  - **`Matched Automatically`** badge → `com.shop.auth.AuthService` (`0.98`, `high` confidence).
  - Baseline structural risk proxy (`0.44`) **with explicit missing inputs** (`line_coverage`, `historical_defect_rate`, `historical_churn_norm`).
  - **Direct Syntax Dependencies:** `AuthController` (hop `1`) and `OrderService` (hop `2`), each with its exact dependency chain.
  - **Recommended Tests:** `AuthControllerTest`, `AuthServiceTest`, and `OrderServiceTest` (all `syntax_direct`), with `2` other test classes noted as unreached within `max_hops=2`.

**Talking point:** *“Every recommendation links to a concrete AST path, and CodeGuard explicitly states what data it does **not** have—like runtime coverage or Surefire durations.”*

### 4. Interface Contract Change & Evidence Honesty (~45s)
- Replace the change text with: **`Update TokenProvider interface`** (keep `max_hops=2`).
- Click **Analyze Impact**.
- Point to **`JwtTokenProviderTest`** in **Recommended Tests**:
  - Path: `TokenProvider <-[implements/overrides]- JwtTokenProvider ; JwtTokenProvider <-[calls/instantiates]- JwtTokenProviderTest` (`2` hops, strictly `syntax_direct`).
- Point to **Node Details** (auto-updated to **`TokenProvider`**):
  - Shows `JwtTokenProviderTest` has a direct `inferred_heuristic` edge, which explains why the component risk signal notes no 1-hop `syntax_direct` test link—without contradicting the 2-hop `syntax_direct` impact path.

**Talking point:** *“Direct syntax evidence and inferred heuristics are never mixed. An inferred 1-hop shortcut is never mislabeled as a direct syntax dependency.”*

### 5. Ambiguity Handling & Human Override (~45s)
- Enter: **`Update payment handling`** and click **Analyze Impact**.
- Show the **Clarification Needed** panel: ties `PaymentProcessor` (`0.62`) and `PaymentValidator` (`0.62`) and refuses to guess.
- Click **Use This Class** on **`PaymentProcessor`**.
- Point out the **`Manual Target Selected`** pill and `PaymentProcessorTest` recommendation.

**Talking point:** *“Instead of guessing like a generic chatbot, CodeGuard asks the developer to pick the target and records that choice transparently in the report.”*

### 6. Explore Graph Controls & Inspector (~20s)
- Toggle **Show tests** / **Show inferred** / **Show co-change** above the SVG canvas.
- Click any node (e.g. `AuthService` or `OrderService`) to inspect `Ca`, `Ce`, method count, dependents, and dependencies.

### 7. Report Preview & Downloads (~25s)
- Expand **Raw Markdown Report Preview** to show the structured sections (`## 1`–`## 7`, including the non-guarantee caveat).
- Click **Download Markdown** (`codeguard-sample_java_app-report.md`) and **Download JSON** (`codeguard-sample_java_app-report.json`).

---

## Quick Wrap-Up Line for Interviews

> *“CodeGuard AI focuses on trustworthy static engineering intelligence: deterministic AST parsing, strict separation of syntax vs. inferred vs. Git co-change evidence, explicit ambiguity refusal, defensive ZIP handling, and honest limitations—all backed by automated unit, API, edge-case, and browser tests.”*
