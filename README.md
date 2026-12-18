# CodeGuard AI

**Reliability-Aware Regression Testing Platform**

> **Project Status:** Initialized (Weeks 1–2 Foundation). No analysis engine, ML models, backend APIs, or dashboard have been implemented yet.

## Overview

Software changes can introduce regressions, yet running an entire test suite on every commit can be expensive. At the same time, flaky tests produce inconsistent pass/fail outcomes that make it difficult to tell genuine regressions apart from unreliable tests.

CodeGuard AI is a 12-week software engineering and ML research project investigating **Calibrated Reliability-Aware Regression Test Prioritization Under Limited CI Budgets**. Given a code change or pull request (targeting Java projects first), the system aims to:

1. Analyse changed files, classes, and methods from Git diffs.
2. Map affected components, dependencies, and relevant tests.
3. Estimate code-change defect risk $R(c)$ and test reliability $Q(t)$ with calibrated uncertainty.
4. Prioritise tests under constrained CI execution budgets $D(t)$.
5. Classify test failures cautiously (`Regression-associated`, `Flaky-test candidate`, `Environment-related`, `Inconclusive`) with selective rerun suggestions.
6. Provide evidence-backed explanations in a web dashboard and GitHub Actions workflow.

Predictions are always treated as probabilistic decision support, never as definitive truth.

## Initial Conceptual Scoring Model (Hypothesis Baseline)

An initial heuristic baseline to be tested—not assumed optimal—is:

$$P(t, c) = \frac{R(c) \times I(t, c) \times Q(t)}{D(t)}$$

where $R(c)$ is estimated change risk, $I(t, c)$ is test-to-change relevance, $Q(t)$ is estimated test reliability, and $D(t)$ is execution duration/cost. This heuristic will be benchmarked against simpler baselines and learned ranking models.

## Repository Structure

```text
codeguard-ai/
├── README.md
├── .gitignore
├── .env.example
├── pyproject.toml
├── requirements.txt
├── docs/                  # Architecture, research, and project-memory documents
├── repository_analyzer/   # Git diff, Java AST, dependency graph, test mapping (PENDING)
├── ml/                    # Change risk, test reliability, ranking, failure analysis, XAI (PENDING)
├── benchmark/             # Dataset adapters & evaluation harnesses (PENDING)
├── backend/               # FastAPI service, schemas, persistence (PENDING)
├── frontend/              # React + TypeScript dashboard (PENDING)
├── github_action/         # GitHub Actions CI integration (PENDING)
├── experiments/           # Experiment configs, results, reports (PENDING)
├── scripts/               # Utility & reproducibility scripts (PENDING)
├── docker/                # Container configs if needed (PENDING)
└── tests/                 # Cross-module integration & E2E tests (PENDING)
```

> **Note:** Nested subpackages (`ml/change_risk/`, `backend/api/`, `benchmark/defects4j/`, etc.) and `LICENSE` will be created as corresponding modules begin and licensing is chosen.

## Documentation Map

- **Project Status & Memory:** [PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [TASKS.md](docs/TASKS.md), [MILESTONES.md](docs/MILESTONES.md), [PROGRESS_LOG.md](docs/PROGRESS_LOG.md), [HANDOFF.md](docs/HANDOFF.md), [NEXT_STEPS.md](docs/NEXT_STEPS.md)
- **Research & Architecture:** [PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md), [RESEARCH_QUESTIONS.md](docs/RESEARCH_QUESTIONS.md), [SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md), [ROADMAP.md](docs/ROADMAP.md), [DECISION_LOG.md](docs/DECISION_LOG.md), [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)
- **Engineering & Governance:** [MODULE_STATUS.md](docs/MODULE_STATUS.md), [SETUP_GUIDE.md](docs/SETUP_GUIDE.md), [CODE_CONVENTIONS.md](docs/CODE_CONVENTIONS.md), [TESTING.md](docs/TESTING.md), [RISKS.md](docs/RISKS.md), [BLOCKERS.md](docs/BLOCKERS.md), [SECURITY.md](docs/SECURITY.md)
- **Deferred Research Docs** (to be created once literature review, dataset inspection, and experiment designs are completed): `docs/RESEARCH_BACKGROUND.md`, `docs/DATASETS.md`, `docs/ML_METHODOLOGY.md`, `docs/EXPERIMENTS.md`, `docs/EVALUATION_RESULTS.md`.

## Setup

Environment setup and prerequisite installation are pending initial architecture and compute-environment decisions. See [SETUP_GUIDE.md](docs/SETUP_GUIDE.md).

## License

PENDING — open-source license selection to be confirmed by the project owner.
