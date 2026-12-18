# Research Background & Literature Review

> **Status:** Initial literature & prior-art review completed (`T-003`, 2026-12-18). Citations below were verified against primary bibliographic records and official repositories. Additional targeted citations may be added as experiments evolve.

---

## 1. Regression Test Selection & Prioritisation (TCP)

Software regression testing scales poorly when full suites execute on every commit. Classical literature separates suite reduction into **minimization**, **selection (RTS)**, and **prioritisation (TCP)** (Yoo & Harman, 2012, *STVR*). Rothermel et al. (2001, *IEEE TSE*, "Prioritizing Test Cases for Regression Testing") formalized TCP as ordering tests to maximize early fault detection, introducing the **APFD** (Average Percentage of Faults Detected) metric.

Subsequent research moved from pure structural code-coverage heuristics toward data-driven and industrial CI approaches:
- **Predictive Test Selection (Machalica et al., ICSE-SEIP 2019):** At Meta/Facebook scale, ML models trained on code change signals and historical test outcomes cut CI test execution cost by ~50% while detecting >95% of failing tests and >99.9% of faulty commits. Crucially, Machalica et al. identified **test flakiness** as a major pitfall when training ML selectors on historical CI verdicts.
- **ML-Based TCP Surveys (Pan et al., 2022):** Synthesizes the shift toward change metrics, historical fault patterns, execution duration, and repository metadata, while noting persistent challenges in cross-project generalisation, reproducibility, and cost-aware evaluation.

## 2. Change-Risk & Just-in-Time (JIT) Defect Prediction

Estimating whether a code change introduces a defect originates in **Just-in-Time (JIT) defect prediction**:
- **Kamei et al. (2013, *IEEE TSE*):** Established commit-level defect prediction using 14 change metrics covering diffusion (files/subsystems touched), size (lines added/deleted), history, and developer experience.
- **McIntosh & Kamei (2018, *IEEE TSE*):** Demonstrated that fix-inducing change patterns drift over time (*"a moving target"*). Consequently, random cross-validation leaks future commit patterns into historical training folds; **chronological (temporal) validation splits** are mandatory to prevent temporal leakage.

## 3. Flaky Tests & Reliability in CI

Flaky tests pass and fail non-deterministically on unchanged code, eroding developer trust and wasting CI budgets on blind retries:
- **Taxonomy & Empirical Costs (Parry et al., 2022, *ACM TOSEM*):** Systematic survey categorizing flaky test causes (async waits, concurrency, order dependence, resource leaks, environment assumptions), CI cost, detection, and mitigation/quarantine.
- **Coverage-Guided Detection — DeFlaker (Bell et al., ICSE 2018):** Flags failures as flaky candidates without reruns when failing tests execute no code modified since the last passing commit.
- **Order-Dependent Detection — iDFlakies (Lam et al., ICST 2019):** Systematically reorders test suites to uncover order-dependent (OD) vs. non-order-dependent flaky tests, forming part of the foundation for **IDoFT**.
- **Feature-Based Prediction — FlakeFlagger (Alshammari et al., ICSE 2021):** Demonstrates predicting flakiness from static test smells and execution features without brute-force reruns across 24 Java projects rerun 10,000 times (~3.6% flaky tests).
- **Impact on Prioritisation:** Historical TCP algorithms degrade when flaky failures corrupt test-failure histories; moreover, targeted order-dependent prioritization and risk-aware selective reruns aim to reduce expensive blind CI retries.

## 4. Probability Calibration & Cost-Sensitive Decision Support

High ranking accuracy or ROC-AUC does not guarantee reliable probability estimates:
- **Niculescu-Mizil & Caruana (ICML 2005)** showed boosted trees and SVMs systematically distort predicted probabilities compared with logistic regression, introducing Platt scaling and isotonic regression evaluations via **Brier score**.
- **Guo et al. (ICML 2017)** demonstrated modern deep networks are severely overconfident despite high accuracy, popularizing **Expected Calibration Error (ECE)**, reliability diagrams, and temperature scaling.

Calibration is essential in CodeGuard AI because both $R(c)$ and $Q(t)$ inform human trust, budget cutoffs, and selective rerun recommendations.

## 5. Prior-Art Comparison (Including BugPrioritizeAI)

Recent systems already combine code changes, test metadata, ML ranking, and explainability. **BugPrioritizeAI** (Kalyani et al., *Scientific Reports*, Dec 2025, DOI: `10.1038/s41598-025-31851-z`) is a direct contemporary system to compare honestly against:

| Dimension | Traditional Coverage / History TCP | Meta Predictive Test Selection (2019) | **BugPrioritizeAI / BugTestRankNet** (Kalyani et al., 2025) | **CodeGuard AI** (Proposed Research Scope) |
|---|---|---|---|---|
| **Primary Inputs** | Coverage or pass/fail history | Diff features + historical test runs | **Bug report text** + code changes + test metadata | Git diff / Java AST / dependency graph + optional JaCoCo + test history (no bug report required) |
| **Core Model** | Greedy heuristics | Boosted trees (selection) | Attention-based neural ranker (`BugTestRankNet`) | Transparent calibrated baselines (`LogReg`, `LightGBM`/trees) vs. learned rankers |
| **Change-Risk Modeling** | Usually absent | Implicit via diff features | Implicit in multimodal features | Explicit, calibrated $R(c)$ evaluated under temporal/project-held-out splits |
| **Test Reliability Modeling** | Usually ignored | Noise mitigation / filtering | Median imputation for noisy/missing metadata | Explicit calibrated $Q(t)$ trained on flakiness benchmarks, kept distinct from relevance $I(t,c)$ |
| **Execution Cost / Budget** | Cost-unaware APFD or cost-cognizant APFDc | Compute-cost reduction target | APFD, NDCG, Precision@k | Explicit budget-constrained evaluation (10%, 25%, 50%) & cost $D(t)$ trade-offs |
| **Post-Failure Diagnosis & Reruns** | None | None | None (stops at ranking) | 4-class evidence-backed failure analysis + selective rerun recommendations |
| **Explainability** | Traceability only | Feature importance | SHAP on test rankings | Feature attributions / SHAP + changed-method evidence + calibration confidence |

### Verified Positioning & Open Questions
CodeGuard AI **is not** the first work to apply ML, code changes, or SHAP to test case prioritisation (`BugPrioritizeAI` and `Predictive Test Selection` already exist). Rather, CodeGuard AI investigates a **specific, narrower gap**:
1. **Commit/PR-time operation without bug reports:** Unlike `BugPrioritizeAI`, which relies on linked textual bug reports, regression prioritization in CI must work directly from code diffs and test history before a bug report exists.
2. **Decoupled, calibrated risk & reliability signals:** Treating test reliability $Q(t)$ and change risk $R(c)$ as explicit calibrated quantities rather than conflating relevance with flakiness—and measuring whether they help under strict CI execution budgets.
3. **Closed-loop post-failure triage:** Investigating whether calibrated reliability and change risk improve selective rerun decisions and reduce misleading regression diagnoses (`H4`).

---

## Related Documents

- [PROBLEM_STATEMENT.md](PROBLEM_STATEMENT.md)
- [RESEARCH_QUESTIONS.md](RESEARCH_QUESTIONS.md)
- [DATASETS.md](DATASETS.md) (Pending `T-004` completion)
