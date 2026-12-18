# Project Status

- **Last Updated:** 2026-12-18
- **Project Objective:** Build **CodeGuard AI**, a calibrated reliability-aware regression testing platform and research study evaluating joint risk-, relevance-, reliability-, and cost-aware test prioritisation under constrained CI budgets.
- **Current Phase:** Weeks 1–2 — Research & Foundation
- **Current Milestone:** M1 (Weeks 1–2: Literature review, dataset inspection, architecture & environment decisions, repository scaffold)
- **Overall Completion Estimate:** Initial scaffold only (Milestone M1 in progress; 0 of 7 milestones completed). No production code, ML models, or experiments implemented yet.

## Component Status Summary

- **Completed:** Project directory, Git initialization, `.gitignore`, safe config templates, core documentation, and project memory system.
- **Under Development / In Progress:** Foundation planning and architectural decision review (`D-001`, `D-002`, `D-003`).
- **Not Started:** All functional modules (`repository_analyzer/`, `ml/`, `benchmark/`, `backend/`, `frontend/`, `github_action/`).
- **Blocked / Constrained:** Local heavy Java benchmark execution (`Defects4J`, `BugSwarm`) is constrained by `5.59 GB` free disk space, missing JDK 8/11, missing Maven/Gradle/Docker/SVN, and unconfigured WSL (see [BLOCKERS.md](BLOCKERS.md)).

## Important Unresolved Decisions

1. **D-001:** Compute & dataset execution environment (local disk/WSL/JDK constraints vs. cloud/hybrid).
2. **D-002:** Java AST parsing & test-mapping strategy (`tree-sitter-java` vs. `JavaParser` vs. hybrid).
3. **D-003:** Cross-dataset alignment & joint prioritisation evaluation protocol.

See [DECISION_LOG.md](DECISION_LOG.md), [TASKS.md](TASKS.md), and [NEXT_STEPS.md](NEXT_STEPS.md).
