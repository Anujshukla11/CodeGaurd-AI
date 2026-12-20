"""Reproducible runner for EXP-P-001: Real & [SIMULATED JOINT] Prioritisation + Ablations."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.evaluation import (  # noqa: E402
    evaluate_prioritization_order,
    simulate_flaky_suite_outcomes,
)
from benchmark.flakeflagger.loader import load_flakeflagger_dataset  # noqa: E402
from ml.change_risk.features import (  # noqa: E402
    DIFF_FEATURE_COLUMNS,
    extract_diff_features,
)
from ml.test_ranking import LearnedTestRanker, TestCandidate, rank_tests  # noqa: E402


def _compute_bug_risk_scores(
    cands_df: pd.DataFrame,
    traces_dir: Path,
    szz_commits_path: Path,
) -> dict[tuple[str, int], float]:
    """Predict calibrated Change-Risk R(c) per bug via cross-project LogReg+Sigmoid."""
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    szz_df = pd.read_parquet(szz_commits_path)
    szz_feats = pd.DataFrame([extract_diff_features(str(d or "")) for d in szz_df["diff_unified"]])
    szz_X = szz_feats[list(DIFF_FEATURE_COLUMNS)]
    szz_y = szz_df["is_buggy_commit"].astype(int).to_numpy()
    szz_groups = szz_df["project"].astype(str).to_numpy()

    bug_rows = []
    for pid in sorted(cands_df["project"].unique()):
        bt = pd.read_parquet(traces_dir / f"{pid}_bug_traces.parquet")
        for _, r in bt.iterrows():
            patch_txt = str(r.get("minimized_patch") or r.get("fix_commit_diff") or "")
            f = extract_diff_features(patch_txt)
            bug_rows.append({"project": pid, "bug_id": int(r["bug_id"]), **f})
    bug_df = pd.DataFrame(bug_rows)

    risk_map: dict[tuple[str, int], float] = {}
    for pid in sorted(bug_df["project"].unique()):
        tr_mask = szz_groups != pid
        pipe = CalibratedClassifierCV(
            Pipeline(
                [
                    ("imp", SimpleImputer(strategy="median")),
                    ("sc", StandardScaler()),
                    ("clf", LogisticRegression(C=1.0, max_iter=1000, random_state=42)),
                ]
            ),
            method="sigmoid",
            cv=3,
        )
        pipe.fit(szz_X.iloc[tr_mask], szz_y[tr_mask])
        sub = bug_df[bug_df["project"] == pid]
        probs = np.clip(pipe.predict_proba(sub[list(DIFF_FEATURE_COLUMNS)])[:, 1], 0.05, 0.99)
        for (_, brow), p in zip(sub.iterrows(), probs):
            risk_map[(pid, int(brow["bug_id"]))] = float(p)
    return risk_map


def _train_lopo_rankers(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    risk_map: dict[tuple[str, int], float],
    pre_existing_only: bool,
    seed: int = 42,
) -> dict[str, LearnedTestRanker]:
    """Fit one Leave-One-Project-Out LearnedTestRanker per held-out project."""
    all_keys = sorted(bugs_grouped.keys())
    all_projects = sorted({k[0] for k in all_keys})
    rankers: dict[str, LearnedTestRanker] = {}

    for held_proj in all_projects:
        tr_cands: list[TestCandidate] = []
        tr_labels: list[int] = []
        for k in all_keys:
            if k[0] == held_proj:
                continue
            df = bugs_grouped[k]
            r_val = risk_map.get(k, 0.5)
            for _, row in df.iterrows():
                is_fault = int(
                    row["is_pre_existing_trigger"] if pre_existing_only else row["is_trigger_class"]
                )
                tr_cands.append(
                    TestCandidate(
                        test_name=str(row["test_class"]),
                        relevance_i=float(row["static_relevance"]),
                        risk_r=r_val,
                        reliability_q=1.0,
                        duration_d=float(row["duration_seconds"]),
                        prior_fail_rate=0.0,
                        coverage_score=float(row["is_d4j_relevant"]),
                    )
                )
                tr_labels.append(is_fault)
        if len(set(tr_labels)) >= 2:
            rankers[held_proj] = LearnedTestRanker(
                model_type="hist_gbdt", random_state=seed
            ).fit(tr_cands, tr_labels)
    return rankers


def _evaluate_suite_real(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    risk_map: dict[tuple[str, int], float],
    lopo_rankers: dict[str, LearnedTestRanker],
    strategies: list[str],
    budgets: tuple[float, ...],
    pre_existing_only: bool,
    seed: int = 42,
) -> dict[str, dict[str, float]]:
    """Track 3A (EXP-P-REAL): real Defects4J fault detection under time budgets."""
    by_strat: dict[str, list[dict[str, float]]] = {s: [] for s in strategies}
    by_strat["learned_hist_gbdt_prob"] = []
    by_strat["learned_hist_gbdt_cost_norm"] = []

    evaluated_bugs = 0
    for k in sorted(bugs_grouped.keys()):
        df = bugs_grouped[k]
        fault_col = "is_pre_existing_trigger" if pre_existing_only else "is_trigger_class"
        fault_tests = set(df.loc[df[fault_col] == 1, "test_class"].astype(str))
        if not fault_tests:
            continue
        evaluated_bugs += 1
        dur_by_test = dict(zip(df["test_class"].astype(str), df["duration_seconds"].astype(float)))
        r_val = risk_map.get(k, 0.5)
        cands = [
            TestCandidate(
                test_name=str(row["test_class"]),
                relevance_i=float(row["static_relevance"]),
                risk_r=r_val,
                reliability_q=1.0,
                duration_d=float(row["duration_seconds"]),
                prior_fail_rate=0.0,
                coverage_score=float(row["is_d4j_relevant"]),
            )
            for _, row in df.iterrows()
        ]

        for strat in strategies:
            if strat == "random":
                seed_metrics = []
                for s_off in range(5):
                    ordered = [d.test_name for d in rank_tests(cands, strategy="random", seed=seed + s_off)]
                    durs = [dur_by_test[t] for t in ordered]
                    seed_metrics.append(evaluate_prioritization_order(ordered, durs, fault_tests, budgets=budgets))
                avg_m = {
                    mk: float(np.nanmean([sm[mk] for sm in seed_metrics if sm[mk] is not None]))
                    for mk in seed_metrics[0]
                }
                by_strat[strat].append(avg_m)
            else:
                ordered = [d.test_name for d in rank_tests(cands, strategy=strat, seed=seed)]
                durs = [dur_by_test[t] for t in ordered]
                by_strat[strat].append(evaluate_prioritization_order(ordered, durs, fault_tests, budgets=budgets))

        ranker = lopo_rankers.get(k[0])
        if ranker is not None:
            for key_name, cost_norm in [
                ("learned_hist_gbdt_prob", False),
                ("learned_hist_gbdt_cost_norm", True),
            ]:
                ordered = [d.test_name for d in ranker.rank(cands, cost_normalize=cost_norm)]
                durs = [dur_by_test[t] for t in ordered]
                by_strat[key_name].append(
                    evaluate_prioritization_order(ordered, durs, fault_tests, budgets=budgets)
                )

    summary: dict[str, dict[str, float]] = {}
    for strat, items in by_strat.items():
        if not items:
            continue
        keys = items[0].keys()
        summary[strat] = {
            "n_bugs": evaluated_bugs,
            **{
                mk: float(np.nanmean([it[mk] for it in items if it[mk] is not None]))
                for mk in keys
            },
        }
    return summary


def _evaluate_suite_simulated_joint(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    risk_map: dict[tuple[str, int], float],
    lopo_rankers: dict[str, LearnedTestRanker],
    empirical_fail_rates: np.ndarray,
    flakiness_prevalence: float,
    seeds: list[int],
    budgets: tuple[float, ...],
) -> dict[str, dict[str, float]]:
    """Track 3B (EXP-P-SIM) [SIMULATED JOINT]: leak-free noisy Q_hat(t) evaluation."""
    sim_strategies = [
        "random",
        "history_only",
        "relevance_only",
        "risk_relevance_cost",
        "reliability_relevance_cost",
        "conceptual_heuristic",
        "cost_unaware_joint",
        "dampened_joint",
    ]
    by_strat: dict[str, list[dict[str, float]]] = {s: [] for s in sim_strategies}
    by_strat["learned_hist_gbdt_q_gated"] = []

    for k, df in sorted(bugs_grouped.items()):
        fault_tests = set(df.loc[df["is_pre_existing_trigger"] == 1, "test_class"].astype(str))
        if not fault_tests:
            continue
        test_names = df["test_class"].astype(str).tolist()
        dur_by_test = dict(zip(test_names, df["duration_seconds"].astype(float)))
        rel_by_test = dict(zip(test_names, df["static_relevance"].astype(float)))
        cov_by_test = dict(zip(test_names, df["is_d4j_relevant"].astype(float)))
        r_val = risk_map.get(k, 0.5)
        ranker = lopo_rankers.get(k[0])

        for sim_seed in seeds:
            sim_run = simulate_flaky_suite_outcomes(
                test_names=test_names,
                true_fault_tests=fault_tests,
                flakiness_prevalence=flakiness_prevalence,
                empirical_fail_rates=empirical_fail_rates,
                seed=sim_seed + int(k[1]) * 100,
            )
            rng = np.random.default_rng(sim_seed + int(k[1]) * 100 + 7)
            cands: list[TestCandidate] = []
            for t in test_names:
                true_q = sim_run.true_reliability_q[t]
                p_fail_true = 1.0 - true_q
                # Purely historical flaky passes/fails over 20 prior builds (ZERO future fault leakage!)
                past_fails = int(rng.binomial(20, p_fail_true))
                q_est = (20 - past_fails + 19.0) / (20 + 20.0)
                prior_fail = past_fails / 20.0
                cands.append(
                    TestCandidate(
                        test_name=t,
                        relevance_i=rel_by_test[t],
                        risk_r=r_val,
                        reliability_q=q_est,
                        duration_d=dur_by_test[t],
                        prior_fail_rate=prior_fail,
                        coverage_score=cov_by_test[t],
                    )
                )

            for strat in sim_strategies:
                ordered = [d.test_name for d in rank_tests(cands, strategy=strat, seed=sim_seed)]
                durs = [dur_by_test[t] for t in ordered]
                m = evaluate_prioritization_order(
                    ordered,
                    durs,
                    fault_tests,
                    budgets=budgets,
                    flaky_failed_tests=set(sim_run.flaky_failed_tests),
                )
                by_strat[strat].append(m)

            if ranker is not None:
                # Multiply learned fault probability by estimated reliability Q_hat(t)
                X_cands = ranker.candidates_to_frame(cands)
                probs = np.clip(ranker.estimator.predict_proba(X_cands)[:, 1], 0.0, 1.0)
                scored_q = [
                    (float(p * c.reliability_q / (1.0 + np.log1p(c.duration_d))), c)
                    for p, c in zip(probs, cands)
                ]
                scored_q.sort(key=lambda it: (-it[0], it[1].duration_d, it[1].test_name))
                ordered_q = [it[1].test_name for it in scored_q]
                durs_q = [dur_by_test[t] for t in ordered_q]
                by_strat["learned_hist_gbdt_q_gated"].append(
                    evaluate_prioritization_order(
                        ordered_q,
                        durs_q,
                        fault_tests,
                        budgets=budgets,
                        flaky_failed_tests=set(sim_run.flaky_failed_tests),
                    )
                )

    summary: dict[str, dict[str, float]] = {}
    for strat, items in by_strat.items():
        if not items:
            continue
        keys = items[0].keys()
        summary[strat] = {
            mk: float(np.nanmean([it[mk] for it in items if it[mk] is not None]))
            for mk in keys
        }
    return summary


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_p_001.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    traces_dir = d4j_dir / "traces"
    cands_df = pd.read_parquet(traces_dir / "prioritization_candidates.parquet")

    ff_ds = load_flakeflagger_dataset(feature_set="full", include_empirical_rates=True)
    flaky_rows = ff_ds.dataframe[ff_ds.dataframe["flaky"] == 1]
    empirical_fail_rates = (
        1.0 - flaky_rows["empirical_pass_rate"].dropna().to_numpy(dtype=float)
    )
    empirical_fail_rates = empirical_fail_rates[empirical_fail_rates > 0.0]

    risk_map = _compute_bug_risk_scores(
        cands_df, traces_dir, traces_dir / "szz_commits.parquet"
    )
    bugs_grouped = {
        (str(pid), int(bid)): grp.reset_index(drop=True)
        for (pid, bid), grp in cands_df.groupby(["project", "bug_id"], sort=True)
    }

    lopo_pre = _train_lopo_rankers(bugs_grouped, risk_map, pre_existing_only=True, seed=int(cfg["seed"]))
    lopo_all = _train_lopo_rankers(bugs_grouped, risk_map, pre_existing_only=False, seed=int(cfg["seed"]))

    budgets = tuple(float(b) for b in cfg["budgets"])
    print("=== TRACK 3A: EXP-P-REAL (Pre-Existing Trigger Tests Only, 141 Bugs) ===", flush=True)
    real_pre = _evaluate_suite_real(
        bugs_grouped, risk_map, lopo_pre, cfg["strategies"], budgets=budgets, pre_existing_only=True, seed=int(cfg["seed"])
    )
    for strat, m in real_pre.items():
        print(
            f"  {strat:28s} | R@10%={m['recall_at_10pct']:.3f} R@25%={m['recall_at_25pct']:.3f} "
            f"R@50%={m['recall_at_50pct']:.3f} APFD={m['apfd']:.4f} APFDc={m['apfd_c']:.4f} TTFF={m['ttff_seconds']:.3f}s",
            flush=True,
        )

    print("\n=== TRACK 3A (ALL 158 BUGS INCLUDING PATCH-ADDED TESTS — REFERENCE ONLY) ===", flush=True)
    real_all = _evaluate_suite_real(
        bugs_grouped, risk_map, lopo_all, cfg["strategies"], budgets=budgets, pre_existing_only=False, seed=int(cfg["seed"])
    )
    for strat, m in real_all.items():
        print(
            f"  {strat:28s} | R@10%={m['recall_at_10pct']:.3f} R@25%={m['recall_at_25pct']:.3f} "
            f"R@50%={m['recall_at_50pct']:.3f} APFD={m['apfd']:.4f} APFDc={m['apfd_c']:.4f}",
            flush=True,
        )

    sim_results: dict[str, object] = {}
    for prev in cfg["sim_flakiness_prevalences"]:
        print(f"\n=== TRACK 3B: [SIMULATED JOINT] Flakiness={int(prev*100)}% (5 seeds) ===", flush=True)
        sim_res = _evaluate_suite_simulated_joint(
            bugs_grouped,
            risk_map,
            lopo_pre,
            empirical_fail_rates=empirical_fail_rates,
            flakiness_prevalence=float(prev),
            seeds=[int(s) for s in cfg["sim_seeds"]],
            budgets=budgets,
        )
        sim_results[f"flakiness_{int(prev*100)}pct"] = sim_res
        for strat, m in sim_res.items():
            print(
                f"  {strat:28s} | R@10%={m['recall_at_10pct']:.3f} R@25%={m['recall_at_25pct']:.3f} "
                f"APFDc={m['apfd_c']:.4f} WastedFlaky={m['wasted_flaky_before_first_fault']:.3f}",
                flush=True,
            )

    out_path = REPO_ROOT / "experiments" / "results" / "exp_p_001_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "exp_p_real_pre_existing": real_pre,
                "exp_p_real_all_bugs_reference": real_all,
                "exp_p_sim_simulated_joint": sim_results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-P-001 results to: {out_path}")


if __name__ == "__main__":
    main()
