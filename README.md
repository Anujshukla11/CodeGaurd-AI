# CodeGuard AI

**Reliability-Aware Regression Testing Platform**

> **Project Status:** **Milestone M2 COMPLETED** (`T-001`–`T-008`, `33/33` unit/integration tests passing). Literature review, datasets, `repository_analyzer/`, and initial ML baselines (`EXP-Q-001`, `EXP-R-001`, `EXP-P-001`) are verified and logged. Ready to begin **M3** (ML refinement, calibration, & statistical validation).

## Overview

Software changes can introduce regressions, yet running an entire test suite on every commit can be expensive. At the same time, flaky tests produce inconsistent pass/fail outcomes that make it difficult to tell genuine regressions apart from unreliable tests.

CodeGuard AI is a 12-week software engineering and ML research project investigating **Calibrated Reliability-Aware Regression Test Prioritization Under Limited CI Budgets**. Given a code change or pull request (targeting Java projects first), the system aims to:

1. Analyse changed files, classes, and methods from Git diffs (`tree-sitter-java` + optional `JaCoCo`/`Surefire` XML).
2. Map affected components, dependencies, and relevant tests.
3. Estimate code-change defect risk $R(c)$ and test reliability $Q(t)$ with calibrated uncertainty.
4. Prioritise tests under constrained CI execution budgets $D(t)$.
5. Classify test failures cautiously (`Regression-associated`, `Flaky-test candidate`, `Environment-related`, `Inconclusive`) with selective rerun suggestions.
6. Provide evidence-backed explanations in a web dashboard and GitHub Actions workflow.

Predictions are always treated as probabilistic decision support, never as definitive truth.

## Initial Conceptual Scoring Model (Hypothesis Baseline)

An initial heuristic baseline to be tested—not assumed optimal—is:

$$P(t, c) = \frac{R(c) \times I(t, c) \times Q(t)}{D(t)}$$

where $R(c)$ is estimated change risk, $I(t, c)$ is test-to-change relevance, $Q(t)$ is estimated test reliability, and $D(t)$ is execution duration/cost. In `EXP-P-001`, this raw `1/D` baseline is compared directly against a cost-dampened variant (`dampened_joint`: $1 / (1 + \log(1 + D))$) and learned Leave-One-Project-Out rankers (`HistGBDT`); see [EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md).

## Repository Structure

```text
codeguard-ai/
├── README.md
├── LICENSE                # MIT License (original CodeGuard AI code)
├── .gitignore
├── .env.example
├── pyproject.toml
├── requirements.txt
├── docs/                  # Architecture, research, and project-memory documents
├── repository_analyzer/   # Git diff, Java AST, dependency graph, test mapping (IMPLEMENTED)
├── ml/                    # Risk, reliability, ranking (BASELINE DONE); failure analysis & XAI (PENDING)
├── benchmark/             # FlakeFlagger & Defects4J adapters, SZZ tracer, eval metrics (IMPLEMENTED)
├── backend/               # FastAPI service, schemas, persistence (PENDING)
├── frontend/              # React + TypeScript dashboard (PENDING)
├── github_action/         # GitHub Actions CI integration (PENDING)
├── experiments/           # Verified configs and EXP-{Q,R,P}-001 JSON results
├── scripts/               # Reproducible benchmark builders & experiment runners
├── docker/                # Container configs if justified later (PENDING)
└── tests/                 # Environment smoke & cross-module tests
```

## Documentation Map

- **Project Status & Memory:** [PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [TASKS.md](docs/TASKS.md), [MILESTONES.md](docs/MILESTONES.md), [PROGRESS_LOG.md](docs/PROGRESS_LOG.md), [HANDOFF.md](docs/HANDOFF.md), [NEXT_STEPS.md](docs/NEXT_STEPS.md)
- **Research & Architecture:** [PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md), [RESEARCH_BACKGROUND.md](docs/RESEARCH_BACKGROUND.md), [RESEARCH_QUESTIONS.md](docs/RESEARCH_QUESTIONS.md), [DATASETS.md](docs/DATASETS.md), [SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md), [EXPERIMENTS.md](docs/EXPERIMENTS.md), [EXPERIMENT_LOG.md](docs/EXPERIMENT_LOG.md), [EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md), [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md), [ROADMAP.md](docs/ROADMAP.md), [DECISION_LOG.md](docs/DECISION_LOG.md), [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)
- **Engineering & Governance:** [MODULE_STATUS.md](docs/MODULE_STATUS.md), [SETUP_GUIDE.md](docs/SETUP_GUIDE.md), [CODE_CONVENTIONS.md](docs/CODE_CONVENTIONS.md), [TESTING.md](docs/TESTING.md), [RISKS.md](docs/RISKS.md), [BLOCKERS.md](docs/BLOCKERS.md), [SECURITY.md](docs/SECURITY.md)
- **Deferred Research Doc** (to be authored during `T-009` M3 model refinement): `docs/ML_METHODOLOGY.md`.

## Setup

See [SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for verified host constraints and approved hybrid local Windows + Google Colab setup rules.

## License

Licensed under the [MIT License](LICENSE). Third-party benchmark datasets referenced in [DATASETS.md](docs/DATASETS.md) remain governed by their own upstream licenses and are excluded from this repository.
