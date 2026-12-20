# CodeGuard AI

**An Intelligent Code Change Planning, Risk Analysis, and Regression Testing Platform**

> **Project Status (`2026-12-21`):** **Audit Completed & `M3` In Progress** (`D-001`–`D-009` approved; root [AGENTS.md](AGENTS.md) added). `M1` foundation, `repository_analyzer/` v1 (`T-016` AST/graph fixes underway), and `EXP-Q-001` are verified. Earlier `EXP-R-001` and `EXP-P-001` runs are preserved as **historical preliminary baselines** pending remediation of `ISS-001`–`ISS-004` ([ISSUES.md](docs/ISSUES.md)).

## Overview

CodeGuard AI is a repository-grounded engineering intelligence platform (Java first) designed to help developers across three stages of software development:

1. **Before Coding — Change Planning:** Inspect actual repository structure and dependencies, classify affected files, propose a dependency-ordered task plan with evidence, and keep human approval in control.
2. **During Coding — Change Awareness:** Compare actual Git modifications against an approved plan (`plan-vs-diff`) to spot missed dependencies and unplanned edits.
3. **After Coding — Risk Analysis & Regression Testing:** Analyse Git diffs, separate **Component Risk**, **Change Risk**, and **Propagation Risk**, estimate test reliability $Q(t)$, prioritise tests under limited CI budgets, classify failures cautiously, and explain every recommendation.

**Two-Layer Rule (`D-007`):** Deterministic / validated-ML engineering intelligence is the sole source of truth and operates **100% independently of any external LLM API**. An optional LLM layer may only translate requests and explain verified structured outputs.

## Initial Conceptual Scoring Model (Hypothesis Baseline)

An initial heuristic baseline to be tested—not assumed optimal—is:

$$P(t, c) = \frac{R(c) \times I(t, c) \times Q(t)}{D(t)}$$

where $R(c)$ is estimated change risk, $I(t, c)$ is test-to-change relevance, $Q(t)$ is estimated test reliability, and $D(t)$ is execution duration/cost. Preliminary `EXP-P-001` comparisons against `dampened_joint` ($1 / (1 + \log(1 + D))$) and Leave-One-Project-Out rankers live in [EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md) *(marked preliminary pending `ISS-003`/`ISS-004` fixes)*.

## Repository Structure

```text
codeguard-ai/
├── AGENTS.md                  # Universal agent, architecture & research-integrity rules
├── README.md
├── LICENSE                    # MIT License (original CodeGuard AI code)
├── .gitignore
├── .env.example
├── pyproject.toml
├── requirements.txt
├── docs/                      # Architecture, research, and project-memory documents
├── repository_analyzer/       # Git diff, Java AST, dependency graph, XML parsers (UPGRADING: T-016)
├── architecture_intelligence/ # Planned: typed graph, metrics, 3 distinct risks (T-020)
├── change_planner/            # Planned: change planning, task DAG, plan-vs-diff (T-022)
├── ml/                        # Risk, reliability, ranking (baselines); failure analysis & XAI (T-023)
├── benchmark/                 # FlakeFlagger & Defects4J adapters, SZZ tracer, eval metrics
├── backend/                   # Planned: FastAPI + portable SQLite persistence (T-024)
├── frontend/                  # Planned: React + TypeScript dashboard (T-025)
├── github_action/             # Planned: GitHub Actions CI integration (T-026)
├── experiments/               # Configs and preserved JSON results (incl. preliminary baselines)
├── scripts/                   # Reproducible benchmark builders & experiment runners
├── docker/                    # Deferred container configs
└── tests/                     # Environment smoke & cross-module tests
```

## Documentation Map

- **Governance & Memory:** [AGENTS.md](AGENTS.md), [PROJECT_STATUS.md](docs/PROJECT_STATUS.md), [TASKS.md](docs/TASKS.md), [MILESTONES.md](docs/MILESTONES.md), [PROGRESS_LOG.md](docs/PROGRESS_LOG.md), [HANDOFF.md](docs/HANDOFF.md), [NEXT_STEPS.md](docs/NEXT_STEPS.md)
- **Research & Architecture:** [PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md), [RESEARCH_BACKGROUND.md](docs/RESEARCH_BACKGROUND.md), [RESEARCH_QUESTIONS.md](docs/RESEARCH_QUESTIONS.md), [DATASETS.md](docs/DATASETS.md), [SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md), [EXPERIMENTS.md](docs/EXPERIMENTS.md), [EXPERIMENT_LOG.md](docs/EXPERIMENT_LOG.md), [EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md), [DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md), [ROADMAP.md](docs/ROADMAP.md), [DECISION_LOG.md](docs/DECISION_LOG.md), [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)
- **Engineering & Quality:** [MODULE_STATUS.md](docs/MODULE_STATUS.md), [ISSUES.md](docs/ISSUES.md), [RISKS.md](docs/RISKS.md), [BLOCKERS.md](docs/BLOCKERS.md), [SETUP_GUIDE.md](docs/SETUP_GUIDE.md), [CODE_CONVENTIONS.md](docs/CODE_CONVENTIONS.md), [TESTING.md](docs/TESTING.md), [SECURITY.md](docs/SECURITY.md)
- **Deferred Research Doc** (to be authored during `T-019`): `docs/ML_METHODOLOGY.md`.

## Setup

See [SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for verified host constraints and approved hybrid local Windows + Google Colab setup rules.

## License

Licensed under the [MIT License](LICENSE). Third-party benchmark datasets referenced in [DATASETS.md](docs/DATASETS.md) remain governed by their own upstream licenses and are excluded from this repository.
