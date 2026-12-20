# Research Questions & Hypotheses

> **Status:** Core research framing (`RQ1`–`RQ4`) established `2026-12-18`; secondary extension **`RQ5`** (Architecture-Aware Impact Analysis) added `2026-12-21` per approved Decision [D-008](DECISION_LOG.md). Existing `EXP-R-001` and `EXP-P-001` runs are **preliminary baselines** pending remediation of `ISS-001`–`ISS-004`.

## Central Research Direction

**Calibrated Reliability-Aware Regression Test Prioritization Under Limited CI Budgets**

## Primary Research Question

**RQ1:** Can regression-test prioritisation improve early fault detection under constrained CI execution budgets by jointly considering code-change risk, test relevance, test reliability, and execution cost?

### Supporting Sub-Questions (To Be Refined After Literature Review)

- **RQ2 (Calibration & Reruns):** Can calibrated reliability estimates and selective rerun recommendations reduce misleading regression diagnoses caused by flaky tests without missing genuine regressions?
- **RQ3 (Generalisation & Temporal Validity):** How well do change-risk, test-reliability, and ranking models generalise across temporal commit splits and unseen projects?
- **RQ4 (Heuristic vs. Learned Ranking):** When and under what feature/data availability does a learned ranking model outperform a transparent weighted heuristic or simpler baselines (random, historical-failure, coverage-only, change-impact-only)?
- **RQ5 (Secondary Extension — Architecture-Aware Impact Analysis, `D-008`):** Does a typed, provenance-tagged dependency graph (excluding package-wildcard cliques, adding field/parameter/return/override edges and separated co-change history) improve affected-file identification, static test selection, and change-risk prediction compared with simpler diff/file or v1-graph baselines? *(Note: evaluated using historical commits as lower-bound ground truth with explicit limitations; does not replace `RQ1`–`RQ4`.)*

## Initial Hypotheses (Unvalidated — To Be Tested)

- **H1:** Incorporating code-change risk information improves test prioritisation compared with test-history-only baselines.
- **H2:** Incorporating test-reliability estimates improves prioritisation and failure-interpretation quality compared with change-relevance-only baselines.
- **H3:** Jointly combining change risk, test relevance, reliability, and execution cost improves fault detection under limited execution budgets (e.g., 10%, 25%, 50%).
- **H4:** Calibrated confidence and selective rerun recommendations reduce misleading failure diagnoses compared with uncalibrated pass/fail decisions.

## Initial Conceptual Scoring Baseline

A transparent heuristic candidate to evaluate as a baseline (not assumed optimal):

$$P(t, c) = \frac{R(c) \times I(t, c) \times Q(t)}{D(t)}$$

Where:
- $R(c) \in [0, 1]$: estimated defect risk of code change $c$.
- $I(t, c) \ge 0$: relevance of test $t$ to code change $c$.
- $Q(t) \in [0, 1]$: estimated reliability of test $t$ (distinct from relevance: a flaky test can still be highly relevant).
- $D(t) > 0$: estimated execution duration or cost of test $t$.

### Open Methodological Questions (Unresolved Assumptions)

- **Assumption 1 (Multiplicative vs. Additive / Learned Combination):** Multiplying $R(c) \times I(t, c)$ acts uniformly across tests for a single commit $c$, meaning $R(c)$ primarily modulates cross-commit urgency or budget allocation unless risk is computed at method/file granularity $R(c, m)$ and propagated to test $t$. This needs formal formulation and ablation.
- **Assumption 2 (Flaky Test Down-weighting Risk):** Down-weighting a noisy but relevant test via $Q(t)$ could hide a real regression if that test is the only coverer of a risky method. Alternatives such as risk-adjusted rerun budgets or confidence-weighted ranking must be compared.
- **Assumption 3 (Cross-Dataset Joint Ground Truth):** Existing public benchmarks (Defects4J, FlakeFlagger, IDoFT, BugSwarm) do not natively share unified labels for both real regression bugs and empirical flakiness on the exact same test traces. This alignment problem must be resolved rigorously before running joint experiments (Decision D-003).

## Related Documents

- [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md)
- [DECISION_LOG.md](DECISION_LOG.md)
- [EXPERIMENT_LOG.md](EXPERIMENT_LOG.md)

