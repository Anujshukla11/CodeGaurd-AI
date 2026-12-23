# Research Direction & Methodology Reassessment (`T-018.1`)

> **Date:** 2026-12-23  
> **Scope:** Read-only forensic root-cause analysis and research redesign checkpoint **before `T-020`**. No models, code, or existing experiment outputs were modified. All numbers below come directly from read-only inspection of `prioritization_candidates_v2.parquet`, `szz_commits_v2.parquet`, `exp_r_002_fold_audit.json`, and `exp_p_002_results.json`.

---

## 1. Current Approach & Its Structural Limitations

Our current M3 baselines evaluate three decoupled pieces:
1. **`R(c)` (`EXP-R-002`):** Commit-level binary defect-inducing classifier trained on SZZ v2 labels (`1,132` commits, `199` buggy across `5` Defects4J projects).
2. **`Q(t)` (`EXP-Q-001`):** Static/snapshot flakiness classifier trained on FlakeFlagger (`22,236` tests, `24` Java projects, `811` flaky).
3. **`P(t, c)` (`EXP-P-002` & `EXP-P-SIM-002`):** Independent per-test scoring on `141` pre-existing-trigger Defects4J bugs (`10,567` pairs), combining discrete static AST relevance `I_v2(t, c)`, raw or log-dampened duration `D(t)`, neutral `R=1.0`, and simulated past-only reliability `Q_hat(t)` (`[SIMULATED JOINT]`).

**Core takeaway:** Our disappointing incremental deltas (`dampened_joint` vs. `relevance_only` = `+0.0142` n.s.; `pointwise_hist_gbdt` trailing `dampened_joint` on `static_only`) are **NOT primarily caused by picking the wrong constant in a formula**. Forensic analysis shows they come from **mismatch between our current formulation, feature granularity, tie-breaking, and benchmark construction**.

---

## 2. Forensic Root-Cause Analysis (Observed Evidence)

### 2.1 Why `relevance_only` Already Performs So Well (`R@10%=0.710`, `APFDc=0.8822`)
Three compounding effects inflate `relevance_only`:
1. **Hidden duration tie-breaking:** On **`63 / 141` (`44.7%`) bugs**, at least one non-trigger test **ties** with the top trigger's exact `static_relevance` score. Because `rank_tests` breaks ties by `(duration_d ASC, test_name)`, `relevance_only` **already gained `+0.0312` `R@10%` from test speed**:
   - `relevance_only` + shortest-duration tie-break: **`R@10% = 0.7103`**, `APFDc = 0.8822`
   - `relevance_only` + random tie-break: **`R@10% = 0.6791`**, `APFDc = 0.8691`
   - `relevance_only` + slow-first tie-break: **`R@10% = 0.6465`**, `APFDc = 0.8589`
2. **Project imbalance (`Lang` dominates):** `Lang` contributes `60 / 141` (**`42.6%`**) bugs and scores **`R@10% = 0.908`**, whereas the other 4 projects combined (`81 / 141`) score only **`0.564`** (`Cli 0.360`, `Csv 0.667`, `Codec 0.678`, `Time 0.684`). `commons-lang` is largely independent utility classes (median `88` test classes, `28.45s`, yet only `4` relevant / `9` static-positive classes), making `<Class>Test` trivial to rank near `#1`.
3. **Surgically minimized Defects4J bugs:** **`125 / 141` (`88.7%`)** bugs have **only `1` triggering test class** (`2`: 12, `3`: 1, `4`: 1, `5`: 2), and **median changed methods per bug = `1.0`** (`p75 = 2.0`). Real pull requests are broader and touch multiple interacting components.

### 2.2 Why `dampened_joint` Adds Only `+0.0142` (`p_holm=0.50`, `nz=2`) Over `relevance_only`
- Across all `141` bug suites, `1 + log1p(duration_seconds)` is tiny: `p10=1.0020`, `p25=1.0060`, **`p50=1.0169`**, **`p75=1.0497`**, `p90=1.1133`, `p95=1.2863`.
- Because `static_relevance` jumps in large discrete steps (`0.15, 0.1875, 0.25, 0.375, 0.65, 0.80, 0.90`), dividing by `1.02–1.05` **cannot reorder tests across relevance tiers**; it only changed `R@10%` on **2 bugs** (`Csv-5`: `0.0 → 1.0`, `TTFF 1.509s → 0.097s`; `Lang-42`: `0.0 → 1.0`, `TTFF 10.878s → 0.390s`).
- **Crucial empirical finding on test duration:** Real triggering tests are **slower**, not faster, than non-triggers — median **`0.0385s` vs. `0.0170s` (`2.26x`)**, mean **`1.2527s` vs. `0.2621s` (`4.78x`)**. Dividing aggressively by raw `D(t)` therefore penalizes thorough regression tests behind tiny helpers.

### 2.3 Why `PointwiseTestRanker` Showed No Consistent Advantage
1. **Starved feature space (`static_only`):** With only **`2` features** (`relevance_i` across ~`8` discrete values + `log_duration`), a tree model has almost no extra information beyond sorting by `relevance_i`.
2. **Wrong training objective:** Pointwise binary log-loss optimizes *global* fault probability across suites of wildly different sizes (`Csv` median `10` tests → ~`10%` positive; `Time` median `122` tests → ~`0.8%` positive), **not** within-bug top-K ranking or budget recall.

### 2.4 Why Coarse Coverage (`is_d4j_relevant`) Helped `Codec` (`0.678 → 0.772`) and Crushed `Cli` (`0.360 → 0.155`)
- **Root cause proven quantitatively:** In `Cli` (`n=29`, median `23` tests, `0.29s`), **`45.6%`** of non-triggers have `is_d4j_relevant = 1` (consuming `61.9%` of runtime), and **`0.0%`** of real `Cli` triggers had `static_relevance >= 0.85` (`0.80`: 7, `0.65`: 10, `0.375`: 14, `0.25`: 9, `0.0`: 1).
- Thus `hybrid = max(I_v2, 0.85 * is_d4j_relevant)` promoted **`312 / 316`** coarse non-trigger `Cli` tests to `0.85`, **burying every real `Cli` trigger below unrelated tests**.
- By contrast, in `Codec`, only **`14.0%`** of non-triggers have `is_d4j_relevant = 1` (`26.1%` runtime), so class-level coverage acted as a genuine filter. In `Csv` (`96.8%` runtime covered!), binary class-level coverage provides almost zero pruning!

### 2.5 Why Non-Trigger Noise Is Still `55.2%`
Exact breakdown across `9,205` non-trigger vs. `166` trigger `(bug, test_class)` pairs in `prioritization_candidates_v2.parquet`:

| Graph Distance / Score | Trigger Rows | Non-Trigger Rows | Precision | Diagnosis |
|---|---:|---:|---:|---|
| `graph_distance = 1` | 141 | 1,639 | **7.9%** | Direct dependents include widely imported utilities/base classes |
| `graph_distance = 2` | 19 | 1,726 | **1.1%** | Transitive explosion |
| `graph_distance = 3` | **0** | 832 | **0.0%** | Pure noise (`max_hops=4` too wide without edge weighting!) |
| `graph_distance = 4` | **0** | 485 | **0.0%** | Pure noise |
| Unreachable (`-1`) | 6 | 4,523 | 0.1% | True AST misses (reflection, dynamic dispatch, XML config, etc.) |
| `static_relevance = 0.80` | 76 | 222 | 25.5% | Simple-name method collisions (`parse`, `format`, etc.) inflate scores |

**`1,317` non-trigger tests (`832 + 485`) are lit up at hops `3–4` with ZERO real triggers!**

### 2.6 Dataset Construction, SZZ Confound & Sampling Bias (`EXP-R-002`)
- **Size confound remains dominant:** In `szz_commits_v2.parquet`, Spearman correlations with `is_buggy_commit` are: `total_churn` **`+0.4623`** (`p=5.29e-61`), `num_hunks` **`+0.4231`**, `num_files_changed` **`+0.3954`**, `change_entropy` **`+0.3790`**—versus `repo_prior_max_file_commits` **`+0.0449` (`p=0.131`, n.s.)** and `repo_prior_author_commits` **`-0.1192` (`p=5.83e-05`)**.
- **Defect4J sampling:** Sampled prevalence (`17.58%`) is `10x–19x` higher than natural window rates (`0.90%–1.80%`); `Lang` is `38.8%` of `szz_commits_v2` commits.
- **Implication:** With only `5` repositories and minimized `1`-method patches, we are near the **ceiling of what commit-level churn + single-scalar test scores can distinguish**.

---

## 3. Alternative Approaches & Verified Literature Comparison

### Verified Primary References
- **SZZ evaluation & bias:** Da Costa et al. (*IEEE TSE*, 2017, 43(7):641–657) — *multi-criteria SZZ evaluation framework showing variant inflation & long time-gaps*; Rosa et al. (*ICSE*, 2021) — *developer-informed oracle evaluating B-SZZ/AG-SZZ/RA-SZZ/MA-SZZ*.
- **Change impact & RTS:** Ren et al. (*OOPSLA*, 2004) — *Chianti* (atomic Java changes mapped to affected JUnit tests); Gligoric et al. (*ISSTA*, 2015) — *Ekstazi* (lightweight dynamic class-level RTS); Legunsen et al. (*ASE*, 2017) — *STARTS* (static class-dependency RTS).
- **Similarity / diversity TCP:** Miranda et al. (*ICSE*, 2018) — *FAST* family (scalable diversity/similarity-based TCP prioritizing dissimilar tests over redundant ones).
- **ML / LTR / RL TCP & real CI datasets:** Spieker et al. (*ISSTA*, 2017) — *RETECS*; Bertolino et al. (*ICSE*, 2020) — *Learning-to-Rank vs. Ranking-to-Learn in CI*; Bagherzadeh et al. (*IEEE TSE*, 2022) — *Reinforcement Learning for TCP*; Elbaum et al. (*FSE*, 2014) — *GSDTSR*; Mattis et al. (*MSR*, 2020) — *RTPTorrent* (`20` Java repos, `100k+` TravisCI builds, `CC-BY-4.0`, `~5.0 GB` zip on Zenodo).

### A. Change-Risk Prediction Alternatives

| Approach | How It Works | Pros | Cons | Complexity | Fit for CodeGuard |
|---|---|---|---|---|---|
| **Keep commit-only `R(c)` (current)** | Diff + repo history predicts commit buggy label | Simple, reproducible, beats churn on 5/5 held-out repos | Size-confounded (`r=+0.46`); **useless for within-1-PR test ordering** | Low | Keep as **cross-PR budget/triage indicator only** |
| **Component / File-level Risk + Structural Metrics** | Score each class/file using past defects (latency-safe), churn, `Ca`/`Ce`/Instability, centrality, complexity | Directly differentiates *which changed file inside a multi-file PR* is riskier! Feeds both **change planning** and **test ranking** | Needs careful aggregation; SZZ noise still affects historical defect count | Low–Med | **HIGH (Recommended!)** |
| **Method-level / Architectural Risk Signals** | Separate **Component Risk**, **Change Risk**, **Propagation Risk** | Matches real developer reasoning ("what is fragile vs. what changed vs. blast radius") | Must validate each score independently, not merge blindly | Med | **HIGH (Core to `T-020`!)** |
| **Deep code / Graph models (GNN, CodeBERT)** | End-to-end embeddings over code/graphs | Rich semantic signal on massive corpora | Overfits on 5 repos / `199` positives; violates lean disk/CPU budget | High | **DEFER (`T-031`)** |

### B. Test Prioritisation Formulations (Core Comparison!)

| Formulation | How It Works | Pros | Cons | Complexity | Verdict |
|---|---|---|---|---|---|
| **1. Independent per-test scoring (current)** | Compute `P(t, c)` per test, sort descending | Simple, fast, transparent | Ignores **redundancy** (runs 10 near-identical tests on the same helper first!), weak `R(c)` role, sensitive to discrete ties | Low | Keep as **baseline only** |
| **2. Two-stage: Impact Selection → Cost/Reliability Ranking** | Stage 1 uses typed `architecture_intelligence/` (changed methods → direct dependents, max 1–2 weighted hops, `syntax_direct` prioritized over `inferred_heuristic`) to **select** affected candidate set; Stage 2 ranks within Stage 1 by fine-grained overlap + risk + **calibrated reliability / selective rerun policy** | Directly attacks `55.2%` non-trigger noise (`dist>=3` drops `1,317` false positives!); matches `Chianti`/`STARTS` & feeds **Change Planning** directly! | Must not hard-drop missed reflection/dynamic tests (rank fallback tier behind Stage 1!) | Low–Med | **RECOMMENDED PRIMARY** |
| **3. Budget-constrained Diverse Selection (Submodular / FAST-style)** | Pick tests greedily maximizing *marginal* newly covered affected components/methods per cost unit (e.g., `marginal_gain / sqrt(D)` or similarity distance) | Prevents running 10 tests touching the same method while another changed method has 0 tests! Natural fit for `10%/25%/50%` budgets | Minimal advantage on 1-method Defects4J bugs (`125/141` single-trigger!), **huge value on real multi-file PRs!** | Med | **INVESTIGATE** (evaluate on multi-method subset + real repos!) |
| **4. Pairwise / Listwise LTR (LambdaMART / XGBRanker)** | Optimizes within-bug ranking (`NDCG`) over rich features | Solves pointwise global log-loss mismatch | Still only `141` bugs (`125` single-trigger, `42.6%` `Lang`) — **high risk of overfitting unless trained on real CI history (`RTPTorrent`)!** | Med | **ONLY** if adding real CI history (`RTPTorrent` via Colab) |
| **5. Non-punitive Reliability Handling (Triage, NOT Blind Demotion)** | Instead of multiplying `I * Q` blindly (which hides real bugs when a flaky test covers a risky method!), **keep highly relevant flaky candidates ranked near the top with a `"flaky-candidate: budget 1–2 reruns / flag"` badge** | Fixes Assumption 2 (`S2` `ΔTTFF` penalty!) and aligns with practical CI workflows (`DeFlaker`-style evidence) | Requires evaluating **joint fault-detection + triage-cost** (`H4`), not just single ranking `APFD` | Low | **HIGH (Recommended!)** |

### C. Architecture Intelligence Precision Alternatives
- **Drop/down-weight `dist >= 3` and wildcard edges** (observed `0.0%` trigger precision at hops 3–4).
- **Replace simple-name method-call collision (`static_relevance = 0.80`) with overload/receiver-aware matching:** track **field variable names → declared field types** (`this.authService.verify()` → exact `AuthService.verify`) + parameter-count match!
- **Two-tier `syntax_direct` vs. `inferred_heuristic` traversal** (weighted hop decay: e.g., `syntax_direct` edge cost `1.0`, `inferred_heuristic` edge cost `2.0`, `co_change` kept in a **separate layer**, never fused silently!).
- **Heavy bytecode/Soot/WALA/JavaParser JVM analysis:** Highest semantic accuracy, **but** requires compiling legacy JDK repos locally — violates `D-001`/`D-002` (`4.57 GB` disk). Keep `tree-sitter-java` + optional `Ekstazi`/`JaCoCo` XML when build outputs exist!

---

## 4. Dataset & Experimental Validity Reassessment

| Question | Can Current Data (`Defects4J 5 repos` + `FlakeFlagger`) Answer It? | Gap / Needed Data |
|---|---|---|
| **Can `EXP-P` validate multi-feature learned ranking (`LambdaMART`, `RQ4`)?** | **No (weakly supported).** `141` bugs (`125` single-trigger, `1`-method median, `42.6%` `Lang`) lack multi-fault PR diversity and real CI failure history. | **`RTPTorrent` (Mattis et al., MSR 2020)** — `20` Java repos, `100k+` TravisCI builds, `CC-BY-4.0`, **`~5.0 GB` zip** → **extract compact subset in Google Colab (`D-001`), never download raw zip locally!** |
| **Can `EXP-R` predict real-world production defect probability?** | **No (ranking trend only).** `17.6%` sampled vs `0.9%–1.8%` natural rate, `19.2x` churn confound, no unrecorded bugs. | Report honestly as **relative SZZ-based ranking benchmark**; add developer-informed/commit-message oracle check (`Rosa et al., 2021`) only if scaling later. |
| **Can `Defects4J + FlakeFlagger` test real flaky regression triage (`H2`, `H4`)?** | **Simulation only (`[SIMULATED JOINT]`).** Defects4J explicitly removes flaky tests; FlakeFlagger has snapshot features only. | `RTPTorrent` real CI pass/fail transitions give *real* historical failure/rerun behavior (though still imperfect flaky vs bug labels without rerun ground truth!). |
| **Do `APFD` / `R@10%` measure the actual developer problem?** | **Partially.** On `Cli` (`0.29s` total!), `10%` budget is `0.029s` (1 test!). Optimizing `0.03s` vs `0.05s` is meaningless in real CI; **developers care about minutes saved, missed-regression risk, flaky triage waste, and *which files/tests to inspect before coding* (`RQ5`)!** | Report **absolute time saved**, **suite fraction**, **recall at meaningful budgets**, **component-coverage breadth**, and **affected-file precision/recall (`RQ5`)** alongside standard `APFDc`/`NDCG`. |

---

## 5. Proposed Experiments (After Approval — Not Yet Executed)

1. **`EXP-P-003` (Two-Stage Impact + Diverse Selection vs. Flat Heuristics):** On *existing* `Defects4J` (separating `Lang` vs `non-Lang` macro-project averages so `Lang` doesn't hide everything!) + **multi-method/multi-file bug subset** (`n_changed_methods >= 2` or `n_triggers >= 2`), compare:
   - Baseline flat `relevance_only` (reporting **both** random & duration tie-breaks!)
   - Two-stage provenance-weighted selection (receiver/field-resolved calls, `dist <= 2` weighted hops)
   - Coverage/component-diverse greedy selection (`marginal_gain`, `FAST`-inspired)
   - *Fix coarse coverage fusion:* Never use `max(I_static, 0.85 * is_d4j_relevant)`; test **multiplicative / tiered refinement** (coverage as a *filter/tie-breaker*, not overriding stronger static hits — fixes `Cli`!)
2. **`EXP-R-003` (`RQ5` Architecture-Metric Ablation):** Add `Ca`, `Ce`, Instability, centrality, and file-level complexity/churn to `szz_commits_v2` (strictly pre-commit!) to test whether **structural architecture features** improve `R(c)` beyond raw churn/diff size (`no_bulk` + `all_commits`).
3. **`EXP-F-001` (`H4` Selective Rerun vs. Blind Demotion):** Compare **punitive `I * Q` down-weighting** vs. **non-punitive keep-and-flag + selective rerun** under `S1`/`S2` (measures `Missed/Delayed Regression Rate` vs `WastedFlaky` vs `Extra Rerun Cost`).
4. **Optional Colab Extension (`EXP-CI-001` on `RTPTorrent`):** Extract `3–5` Java projects' compact build/test verdict tables (`~10–30 MB` Parquet) in Google Colab (`D-001`) to test **real longitudinal CI history + true pairwise/listwise LTR (`LightGBM LambdaMART`)** without guessing on `1`-method Defects4J patches!

---

## 6. Final Recommendation (For Project Owner Decision `D-010`)

### 1. What Should Remain **Unchanged**
- Core **two-layer architecture** (`D-005`, `D-007`): deterministic/ML engineering intelligence independent of LLMs, optional LLM adapter only.
- Portable **SQLite-first persistence**, `plan-vs-diff` core workflow, and deferred items (`D-006`).
- All preserved historical experiments (`EXP-Q-001`, `EXP-R-001`, `EXP-R-002`, `EXP-P-001`, `EXP-P-002`, `EXP-P-SIM-002`) — **never overwrite**.
- Honest statistical standards (`D-008`: Wilcoxon + Holm + effect sizes + **project-macro reporting** alongside pooled!).

### 2. What Should Be **Redesigned**
1. **Test Prioritisation Framing:** Shift from *"chase a magic scalar formula `R*I*Q/D`"* to **Two-Stage Impact Selection → Diverse/Component-Aware Ranking + Non-Punitive Flaky Triage (`rerun/flag`, not blind demotion)**.
2. **Coarse Coverage Fusion:** Replace `max(I_static, 0.85 * is_d4j_relevant)` (which broke `Cli`) with coverage as a **secondary filter/boost tier** behind exact static/contract matches.
3. **Static Graph Precision (`T-020` input):** Add **field-variable → type receiver mapping** (`this.svc.foo()`), cap default impact propagation at **weighted hops `<= 2`** (dropping zero-precision hops `3–4` unless user explores full graph interactively), and keep `co_change` strictly separate.
4. **Evaluation Reporting:** Always report **both `Lang` and `non-Lang` / unweighted 5-project macro means** and **explicit random vs. duration tie-breaking** (since `44.7%` of bugs tie!).

### 3. What Should Be **Investigated Experimentally**
- **Two-stage + diverse selection** on existing Defects4J + real multi-file PR commits (`EXP-P-003`).
- **Component-level & architectural risk features** (`EXP-R-003`, `RQ5`).
- **Non-punitive selective rerun vs. `I*Q` demotion** (`EXP-F-001`, `H4`).
- **Optional decision:** Whether to run a compact **Colab `RTPTorrent` extraction** (`3–5` Java repos) to enable genuine longitudinal CI history & `LambdaMART` testing (`EXP-CI-001`), OR keep the 12-week core focused on Defects4J + FlakeFlagger + Architecture-Aware Change Planning!

### 4. Do `RQ1`–`RQ5` Need Modification?
- **Keep `RQ1`–`RQ5` intact conceptually**, with **sharp, honest refinements**:
  - **`RQ1`:** Clarify comparison against **random-tie and duration-tie `relevance_only`**, macro-project averages, and **two-stage / diversity-aware** selection (not just `R*I*Q/D`).
  - **`RQ2` / `H2` / `H4`:** Focus reliability `Q(t)` on **non-punitive failure triage & selective rerun policies** rather than assuming punitive `I * Q` down-weighting always helps.
  - **`RQ3`:** Explicitly note `5`-repo limitation and `17.6%` vs `0.9%–1.8%` base-rate gap.
  - **`RQ4`:** Evaluate learned ranking (`LambdaMART`/tree rankers) **only if real longitudinal CI data (`RTPTorrent`) is extracted**, otherwise honestly conclude that transparent two-stage heuristics match pointwise ML on small single-trigger Defects4J suites.
  - **`RQ5`:** Elevate in practical priority — **architecture-aware impact analysis** (`T-020`) directly improves *both* pre-coding Change Planning and Stage-1 test selection precision!

### 5. Should `T-020` Proceed As Planned or With Adjustments?
- **Proceed with `T-020`, *WITH 3 Targeted Adjustments* (Do NOT build `T-020` verbatim as originally drafted!):**
  1. **Add lightweight field-variable→type receiver resolution** (either tiny addition inside `repository_analyzer/` or `architecture_intelligence/`) so `this.authService.verify()` resolves as a direct edge instead of a generic name collision.
  2. **Implement provenance-weighted propagation with default `max_hops = 2`** (distinguishing `syntax_direct` vs `inferred_heuristic` vs separate `co_change` layer) — eliminating the `1,317` zero-precision hops `3–4` false positives while still allowing interactive UI exploration up to hop `4`.
  3. **Explicitly separate the 3 risks** (`Component Risk`, `Change Risk`, `Propagation Risk`) and expose affected **methods/components** cleanly so both **two-stage test selection** (`EXP-P-003`) and **Change Planning** (`T-022`) share the exact same engine!

### Expected Contribution & Honest Boundaries
If redesigned this way, CodeGuard AI's defensible contribution is **NOT** *"a magic formula beat relevance by 20%"* — it is:
1. A **rigorous empirical diagnosis** showing where naive `(R*I*Q)/D`, coarse coverage fusion, SZZ labels, and pointwise ML break down under realistic tie-breaking, duration skew, and flaky-fault overlap.
2. A **unified, deterministic, provenance-aware architecture intelligence engine** powering **both** pre-coding change planning (with `plan-vs-diff`) and two-stage regression impact/triage — **without** depending on an LLM API.
3. A **cautious, non-punitive reliability & selective rerun framework** (`H4`) backed by calibrated uncertainty rather than false certainty.

