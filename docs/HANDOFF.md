# Agent & Session Handoff

## 1. Project Objective & Current Phase
- **Objective:** Build and evaluate **CodeGuard AI**, a calibrated reliability-aware regression testing platform for Java repositories under constrained CI budgets.
- **Current Phase:** Weeks 1–2 (Research & Foundation), Task `T-002` (Architecture & Environment Decisions).

## 2. Completed Work
- Inspected local Windows environment and workspace directory (`C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI`).
- Created `codeguard-ai/` and initialized Git on `main`.
- Created `.gitignore`, `.env.example`, `pyproject.toml`, `requirements.txt`, `README.md`, 10 component `README.md` boundaries, and 29 structured documents under `docs/`.

## 3. Current Task & Exact Status
- **Active Task:** `T-002` — Awaiting project owner review and approval on three foundational decisions (`D-001`, `D-002`, `D-003`).
- **Implementation Status:** Zero production code or ML experiments implemented (intentional per Step 7).

## 4. Important Files & Locations
- Project root: `C:\Users\Jayendra\OneDrive\Desktop\CodeGaurd_AI\codeguard-ai`
- Status & Tasks: [PROJECT_STATUS.md](PROJECT_STATUS.md), [TASKS.md](TASKS.md), [NEXT_STEPS.md](NEXT_STEPS.md)
- Decisions & Blockers: [DECISION_LOG.md](DECISION_LOG.md), [BLOCKERS.md](BLOCKERS.md), [RISKS.md](RISKS.md)

## 5. Relevant Architectural Decisions
- **D-000 (Approved):** Clean top-level module boundaries via `README.md` without empty implementation stubs; deferred creation of 5 evidence-dependent research docs (`RESEARCH_BACKGROUND.md`, `DATASETS.md`, `ML_METHODOLOGY.md`, `EXPERIMENTS.md`, `EVALUATION_RESULTS.md`) until investigation begins.
- **D-001, D-002, D-003 (Open):** Compute environment, Java parser strategy, and cross-dataset evaluation protocol.

## 6. Commands Executed
- Inspected filesystem, Git config, Python `3.10.5`, JDK `25.0.2`, Node `v22.17.0`, WSL (no distros), disk capacity (`5.59 GB` free on `C:`).
- `git init` in `codeguard-ai/` and initial commit verification.

## 7. Test Results
- No tests executed yet (no code modules exist).

## 8. Known Issues & Blockers
- **BLK-001:** Pending approval on `D-001`–`D-003`.
- **Environment warnings:** `5.59 GB` free disk space on `C:`, workspace inside OneDrive, no JDK 8/11, Maven, Gradle, Docker, SVN, or WSL distro.

## 9. Constraints (Do Not Change Without Approval)
- Do not install heavy packages, download raw datasets onto `C:`, or start implementing `repository_analyzer/` / `ml/` until `D-001`, `D-002`, and `D-003` are decided.
- Do not merge Defects4J, FlakeFlagger, IDoFT, and BugSwarm labels without an approved protocol.
- Do not create a remote GitHub repo or push without explicit user approval.

## 10. Recommended Next Action
Discuss and lock Decisions `D-001`, `D-002`, and `D-003` with the user, update `DECISION_LOG.md`, and then start `T-003` (Literature Review) and `T-004` (Dataset Inspection).
