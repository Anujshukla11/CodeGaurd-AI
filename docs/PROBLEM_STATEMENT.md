# Problem Statement

## Background & Motivation

Modern software teams rely on continuous integration (CI) to catch regressions before changes are merged. However, running an entire regression test suite after every commit or pull request becomes slow and costly as repositories grow. Developers face two compounding problems:

1. **Test-selection inefficiency under CI budgets:** Developers often lack reliable, fine-grained signals connecting a specific code change (changed files, classes, methods, and dependencies) to the tests most likely to expose defects introduced by that change.
2. **Test unreliability (flakiness):** Flaky tests pass and fail inconsistently without corresponding code changes. When a test fails in CI, engineers cannot easily distinguish a genuine code regression from an unreliable test or an environmental glitch.

## Core Problem

How can a regression testing platform analyse a software change, estimate defect risk, account for test reliability and execution cost, and prioritise tests under constrained CI execution budgets—while providing calibrated, evidence-backed failure interpretations rather than brittle pass/fail heuristics?

## Intended System Behaviour

Given a code change or pull request (initially targeting Java projects), CodeGuard AI should:

1. Parse Git diffs to identify changed files, classes, and methods.
2. Build or update dependency relationships and map tests to affected components.
3. Estimate defect risk associated with the change.
4. Estimate historical reliability of candidate tests independently of test relevance.
5. Prioritise tests based on relevance, risk, reliability, and execution cost under a specified budget.
6. Analyse test outcomes to categorise failures cautiously into:
   - `Regression-associated`
   - `Flaky-test candidate`
   - `Environment-related`
   - `Inconclusive`
7. Present transparent supporting evidence and selective rerun recommendations.

## Epistemic Boundary (What the System Must Never Claim)

CodeGuard AI is a probabilistic decision-support tool:
- A high-risk prediction does **not** mean a change definitely contains a bug.
- A failed test is **not** automatically a confirmed regression.
- An inconsistent test is a **flaky-test candidate**, not necessarily a confirmed flaky test.
- Failure categories indicate plausible evidence-supported explanations, not definitive root-cause proof.

## Related Documents

- [RESEARCH_QUESTIONS.md](RESEARCH_QUESTIONS.md)
- [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md)
- [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)
