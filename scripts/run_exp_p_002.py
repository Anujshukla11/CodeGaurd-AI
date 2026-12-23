"""Reproducible runner for EXP-P-002 (real) & EXP-P-SIM-002 ([SIMULATED JOINT]).

Preserves `experiments/results/exp_p_001_results.json` unchanged as preliminary history.
Fixes `ISS-003` (strictly equivalent features for heuristic vs pointwise ML models,
no future fix-patch R(c) leakage, dampened cost mode, accurate pointwise naming)
and `ISS-004` (overlapping & adversarial flaky fault-detecting tests, mixed history
baseline, multi-scenario sensitivity, paired Wilcoxon + Holm + bootstrap 95% CIs).
"""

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
from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats  # noqa: E402
from ml.test_ranking.ranker import PointwiseTestRanker, TestCandidate, rank_tests  # noqa: E402


STATIC_ONLY_ML_FEATURES: tuple[str, ...] = ("relevance_i", "log_duration")
STATIC_COV_ML_FEATURES: tuple[str, ...] = ("relevance_i", "coverage_score", "log_duration")
SIM_ML_FEATURES: tuple[str, ...] = ("relevance_i", "reliability_q", "log_duration")


def _make_candidates(df: pd.DataFrame, include_coverage: bool) -> list[TestCandidate]:
    """Build candidates with neutral risk_r=1.0 (zero future fix-patch R(c) leakage!)."""
    return [
        TestCandidate(
            test_name=str(row["test_class"]),
            relevance_i=float(row["static_relevance"]),
            risk_r=1.0,
            reliability_q=1.0,
            duration_d=float(row["duration_seconds"]),
            prior_fail_rate=0.0,
            coverage_score=float(row["is_d4j_relevant"]) if include_coverage else 0.0,
        )
        for _, row in df.iterrows()
    ]


def _train_lopo_pointwise_models(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    feature_columns: tuple[str, ...],
    model_type: str,
    include_coverage: bool,
    seed: int,
) -> dict[str, PointwiseTestRanker]:
    """Fit one Leave-One-Project-Out pointwise binary classifier per held-out project."""
    all_keys = sorted(bugs_grouped.keys())
    all_projects = sorted({k[0] for k in all_keys})
    models: dict[str, PointwiseTestRanker] = {}

    for held_proj in all_projects:
        tr_cands: list[TestCandidate] = []
        tr_labels: list[int] = []
        for k in all_keys:
            if k[0] == held_proj:
                continue
            df = bugs_grouped[k]
            tr_cands.extend(_make_candidates(df, include_coverage=include_coverage))
            tr_labels.extend(df["is_pre_existing_trigger"].astype(int).tolist())
        if len(set(tr_labels)) >= 2:
            models[held_proj] = PointwiseTestRanker(
                model_type=model_type,
                random_state=seed,
                feature_columns=feature_columns,
            ).fit(tr_cands, tr_labels)
    return models


def _summarize_regime_metrics(
    per_bug_metrics: dict[str, list[dict[str, float | int | None]]],
    bug_keys: list[tuple[str, int]],
    reference_method: str,
    comparisons: list[tuple[str, str]],
    n_boot: int,
    seed: int,
) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, dict[str, object]]], dict[str, dict[str, float]]]:
    """Aggregate mean metrics, paired stats (Holm-adjusted), and per-project R@10%."""
    summary: dict[str, dict[str, float]] = {}
    for m_name, items in per_bug_metrics.items():
        if not items:
            continue
        keys = items[0].keys()
        summary[m_name] = {
            "n_bugs": float(len(items)),
            **{
                mk: float(np.nanmean([float(it[mk]) for it in items if it[mk] is not None]))
                for mk in keys
            },
        }

    # Paired stats across exact same bug_keys on R@10%, APFDc, and TTFF
    paired_out: dict[str, dict[str, dict[str, object]]] = {}
    for metric_key in ("recall_at_10pct", "apfd_c", "ttff_seconds"):
        raw_ps: list[float | None] = []
        entries: list[tuple[str, dict[str, object]]] = []
        for cand_m, ref_m in comparisons:
            if cand_m not in per_bug_metrics or ref_m not in per_bug_metrics:
                continue
            vals_a = [float(it[metric_key]) if it[metric_key] is not None else np.nan for it in per_bug_metrics[cand_m]]
            vals_b = [float(it[metric_key]) if it[metric_key] is not None else np.nan for it in per_bug_metrics[ref_m]]
            st = paired_comparison_stats(vals_a, vals_b, n_boot=n_boot, seed=seed, resample_unit="bug_instance")
            raw_ps.append(st["wilcoxon_p"])  # type: ignore[arg-type]
            entries.append((f"{cand_m}_vs_{ref_m}", st))
        adj_ps = holm_bonferroni_adjust(raw_ps)
        paired_out[metric_key] = {}
        for (label, st), adj_p in zip(entries, adj_ps):
            st["wilcoxon_p_holm"] = adj_p
            paired_out[metric_key][label] = st

    # Per-project R@10% diagnostic breakdown (flags smaller projects honestly)
    by_proj: dict[str, dict[str, float]] = {}
    projects = sorted({k[0] for k in bug_keys})
    for pid in projects:
        idxs = [i for i, k in enumerate(bug_keys) if k[0] == pid]
        row_stats: dict[str, float] = {"n_bugs": float(len(idxs))}
        for m_name in (reference_method, *[c[0] for c in comparisons]):
            if m_name in per_bug_metrics:
                vals = [float(per_bug_metrics[m_name][i]["recall_at_10pct"]) for i in idxs]
                row_stats[f"{m_name}_r10"] = float(np.mean(vals))
        by_proj[pid] = row_stats

    return summary, paired_out, by_proj


def _run_real_regime(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    eval_keys: list[tuple[str, int]],
    include_coverage: bool,
    budgets: tuple[float, ...],
    n_boot: int,
    seed: int,
) -> dict[str, object]:
    """Run one strictly apples-to-apples real Defects4J prioritization regime."""
    if not include_coverage:
        ml_feats = STATIC_ONLY_ML_FEATURES
        heuristics = ["random", "cost_only", "relevance_only", "conceptual_heuristic", "dampened_joint"]
        ref_method = "relevance_only"
        comparisons = [
            ("conceptual_heuristic", "relevance_only"),
            ("dampened_joint", "relevance_only"),
            ("dampened_joint", "conceptual_heuristic"),
            ("pointwise_logreg_dampened", "dampened_joint"),
            ("pointwise_hist_gbdt_dampened", "dampened_joint"),
            ("pointwise_hist_gbdt_prob", "relevance_only"),
        ]
    else:
        ml_feats = STATIC_COV_ML_FEATURES
        heuristics = [
            "random",
            "cost_only",
            "coverage_only",
            "hybrid_static_cov",
            "hybrid_static_cov_dampened",
        ]
        ref_method = "hybrid_static_cov"
        comparisons = [
            ("hybrid_static_cov", "coverage_only"),
            ("hybrid_static_cov_dampened", "hybrid_static_cov"),
            ("pointwise_logreg_dampened", "hybrid_static_cov_dampened"),
            ("pointwise_hist_gbdt_dampened", "hybrid_static_cov_dampened"),
            ("pointwise_hist_gbdt_prob", "hybrid_static_cov"),
        ]

    lopo_lr = _train_lopo_pointwise_models(bugs_grouped, ml_feats, "logistic_regression", include_coverage, seed)
    lopo_gbdt = _train_lopo_pointwise_models(bugs_grouped, ml_feats, "hist_gbdt", include_coverage, seed)

    per_bug: dict[str, list[dict[str, float | int | None]]] = {h: [] for h in heuristics}
    for m_key in (
        "pointwise_logreg_prob",
        "pointwise_logreg_dampened",
        "pointwise_hist_gbdt_prob",
        "pointwise_hist_gbdt_raw",
        "pointwise_hist_gbdt_dampened",
    ):
        per_bug[m_key] = []

    for k in eval_keys:
        df = bugs_grouped[k]
        fault_tests = set(df.loc[df["is_pre_existing_trigger"] == 1, "test_class"].astype(str))
        dur_by_test = dict(zip(df["test_class"].astype(str), df["duration_seconds"].astype(float)))
        cands = _make_candidates(df, include_coverage=include_coverage)

        for strat in heuristics:
            if strat == "random":
                seed_ms = []
                for s_off in range(5):
                    ordered = [d.test_name for d in rank_tests(cands, strategy="random", seed=seed + s_off)]
                    seed_ms.append(evaluate_prioritization_order(ordered, [dur_by_test[t] for t in ordered], fault_tests, budgets=budgets))
                avg_m = {
                    mk: float(np.nanmean([float(sm[mk]) for sm in seed_ms if sm[mk] is not None]))
                    for mk in seed_ms[0]
                }
                per_bug[strat].append(avg_m)
            else:
                ordered = [d.test_name for d in rank_tests(cands, strategy=strat, seed=seed)]
                per_bug[strat].append(evaluate_prioritization_order(ordered, [dur_by_test[t] for t in ordered], fault_tests, budgets=budgets))

        for prefix, model_map, modes in (
            ("pointwise_logreg", lopo_lr, [("prob", "none"), ("dampened", "dampened")]),
            ("pointwise_hist_gbdt", lopo_gbdt, [("prob", "none"), ("raw", "raw"), ("dampened", "dampened")]),
        ):
            mdl = model_map[k[0]]
            for label, cmode in modes:
                ordered = [d.test_name for d in mdl.rank(cands, cost_mode=cmode)]
                per_bug[f"{prefix}_{label}"].append(
                    evaluate_prioritization_order(ordered, [dur_by_test[t] for t in ordered], fault_tests, budgets=budgets)
                )

    summary, paired, by_proj = _summarize_regime_metrics(
        per_bug, eval_keys, ref_method, comparisons, n_boot=n_boot, seed=seed
    )
    return {
        "feature_regime": "static_plus_coverage" if include_coverage else "static_only",
        "ml_features": list(ml_feats),
        "risk_r_setting": "neutral_1.0_no_fix_patch_leakage",
        "n_bugs": len(eval_keys),
        "summary": summary,
        "paired_tests_holm": paired,
        "per_project_r10": by_proj,
    }


def _run_sim_scenario(
    bugs_grouped: dict[tuple[str, int], pd.DataFrame],
    eval_keys: list[tuple[str, int]],
    empirical_fail_rates: np.ndarray,
    scenario_name: str,
    flakiness_prevalence: float,
    allow_flaky_fault_tests: bool,
    fault_flaky_rate: float | None,
    seeds: list[int],
    n_builds: int,
    q_alpha: float,
    q_beta: float,
    hist_true_fault_rate: float,
    hist_non_fault_rate: float,
    budgets: tuple[float, ...],
    n_boot: int,
) -> dict[str, object]:
    """Run one [SIMULATED JOINT] scenario averaging per bug across seeds for paired testing."""
    methods = [
        "random",
        "history_flaky_noise_only",
        "history_mixed_signal",
        "relevance_only",
        "conceptual_heuristic",
        "cost_unaware_joint",
        "dampened_joint",
    ]
    # Collect per-bug averages across seeds so paired bug-level tests respect n=141 independence!
    per_bug_avg: dict[str, list[dict[str, float | int | None]]] = {m: [] for m in methods}
    total_fault_instances = 0
    total_flaky_fault_instances = 0
    # Track exact penalty on subset of bugs where >=1 true fault test WAS flaky
    flaky_fault_bug_deltas_r10: list[float] = []
    flaky_fault_bug_deltas_ttff: list[float] = []

    for k in eval_keys:
        df = bugs_grouped[k]
        fault_tests = set(df.loc[df["is_pre_existing_trigger"] == 1, "test_class"].astype(str))
        test_names = df["test_class"].astype(str).tolist()
        dur_by_test = dict(zip(test_names, df["duration_seconds"].astype(float)))
        rel_by_test = dict(zip(test_names, df["static_relevance"].astype(float)))

        seed_buckets: dict[str, list[dict[str, float | int | None]]] = {m: [] for m in methods}
        for sim_seed in seeds:
            sim_run = simulate_flaky_suite_outcomes(
                test_names=test_names,
                true_fault_tests=fault_tests,
                flakiness_prevalence=flakiness_prevalence,
                empirical_fail_rates=empirical_fail_rates,
                seed=sim_seed + int(k[1]) * 100,
                allow_flaky_fault_tests=allow_flaky_fault_tests,
                fault_flaky_rate=fault_flaky_rate,
                scenario_name=scenario_name,
            )
            total_fault_instances += len(fault_tests)
            total_flaky_fault_instances += len(sim_run.flaky_fault_tests)

            rng = np.random.default_rng(sim_seed + int(k[1]) * 100 + 7)
            cands_noise: list[TestCandidate] = []
            cands_mixed: list[TestCandidate] = []
            for t in test_names:
                p_flaky = 1.0 - sim_run.true_reliability_q[t]
                past_flaky_fails = int(rng.binomial(n_builds, p_flaky))
                # Beta-Binomial posterior reliability estimate Q_hat(t) strictly from past `n_builds`
                q_est = (n_builds - past_flaky_fails + q_alpha) / (n_builds + q_alpha + q_beta)
                flaky_rate_only = past_flaky_fails / n_builds
                # Mixed historical failure signal (documented simulation assumption!)
                p_true_hist = hist_true_fault_rate if t in fault_tests else hist_non_fault_rate
                past_real_fails = int(rng.binomial(n_builds, p_true_hist))
                mixed_rate = min(1.0, (past_flaky_fails + past_real_fails) / n_builds)

                cands_noise.append(
                    TestCandidate(t, rel_by_test[t], 1.0, q_est, dur_by_test[t], prior_fail_rate=flaky_rate_only)
                )
                cands_mixed.append(
                    TestCandidate(t, rel_by_test[t], 1.0, q_est, dur_by_test[t], prior_fail_rate=mixed_rate)
                )

            flaky_fails = set(sim_run.flaky_failed_tests)
            for m in methods:
                if m == "history_flaky_noise_only":
                    ordered = [d.test_name for d in rank_tests(cands_noise, strategy="history_only", seed=sim_seed)]
                elif m == "history_mixed_signal":
                    ordered = [d.test_name for d in rank_tests(cands_mixed, strategy="history_only", seed=sim_seed)]
                else:
                    ordered = [d.test_name for d in rank_tests(cands_noise, strategy=m, seed=sim_seed)]
                ms = evaluate_prioritization_order(
                    ordered, [dur_by_test[t] for t in ordered], fault_tests, budgets=budgets, flaky_failed_tests=flaky_fails
                )
                seed_buckets[m].append(ms)

            if sim_run.flaky_fault_tests:
                r_rel = float(seed_buckets["relevance_only"][-1]["recall_at_10pct"])
                r_damp = float(seed_buckets["dampened_joint"][-1]["recall_at_10pct"])
                t_rel = float(seed_buckets["relevance_only"][-1]["ttff_seconds"])
                t_damp = float(seed_buckets["dampened_joint"][-1]["ttff_seconds"])
                flaky_fault_bug_deltas_r10.append(r_damp - r_rel)
                flaky_fault_bug_deltas_ttff.append(t_damp - t_rel)

        for m in methods:
            keys = seed_buckets[m][0].keys()
            per_bug_avg[m].append(
                {
                    mk: float(np.nanmean([float(sm[mk]) for sm in seed_buckets[m] if sm[mk] is not None]))
                    for mk in keys
                }
            )

    comparisons = [
        ("dampened_joint", "relevance_only"),
        ("cost_unaware_joint", "relevance_only"),
        ("dampened_joint", "conceptual_heuristic"),
        ("dampened_joint", "history_mixed_signal"),
    ]
    summary, paired, _ = _summarize_regime_metrics(
        per_bug_avg, eval_keys, "relevance_only", comparisons, n_boot=n_boot, seed=42
    )
    # Also compute paired Wilcoxon + CI directly on `wasted_flaky_before_first_fault`
    wasted_stats: dict[str, dict[str, object]] = {}
    raw_pw: list[float | None] = []
    labels_pw: list[str] = []
    for a_m, b_m in comparisons:
        va = [float(it["wasted_flaky_before_first_fault"]) for it in per_bug_avg[a_m]]
        vb = [float(it["wasted_flaky_before_first_fault"]) for it in per_bug_avg[b_m]]
        st = paired_comparison_stats(va, vb, n_boot=n_boot, seed=42, resample_unit="bug_instance")
        lbl = f"{a_m}_vs_{b_m}"
        wasted_stats[lbl] = st
        raw_pw.append(st["wilcoxon_p"])  # type: ignore[arg-type]
        labels_pw.append(lbl)
    for lbl, ap in zip(labels_pw, holm_bonferroni_adjust(raw_pw)):
        wasted_stats[lbl]["wilcoxon_p_holm"] = ap
    paired["wasted_flaky_before_first_fault"] = wasted_stats

    return {
        "is_simulated": True,
        "scenario_name": scenario_name,
        "flakiness_prevalence": flakiness_prevalence,
        "allow_flaky_fault_tests": allow_flaky_fault_tests,
        "fault_flaky_rate_override": fault_flaky_rate,
        "total_fault_instances": total_fault_instances,
        "total_flaky_fault_instances": total_flaky_fault_instances,
        "flaky_fault_overlap_share": float(total_flaky_fault_instances / max(total_fault_instances, 1)),
        "subset_flaky_fault_n_runs": len(flaky_fault_bug_deltas_r10),
        "subset_flaky_fault_mean_delta_r10_damp_minus_rel": (
            float(np.mean(flaky_fault_bug_deltas_r10)) if flaky_fault_bug_deltas_r10 else None
        ),
        "subset_flaky_fault_mean_delta_ttff_damp_minus_rel": (
            float(np.mean(flaky_fault_bug_deltas_ttff)) if flaky_fault_bug_deltas_ttff else None
        ),
        "summary": summary,
        "paired_tests_holm": paired,
    }


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_p_002.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    cands_df = pd.read_parquet(d4j_dir / "traces" / "prioritization_candidates_v2.parquet")

    ff_ds = load_flakeflagger_dataset(feature_set="full", include_empirical_rates=True)
    flaky_rows = ff_ds.dataframe[ff_ds.dataframe["flaky"] == 1]
    empirical_fail_rates = (1.0 - flaky_rows["empirical_pass_rate"].dropna().to_numpy(dtype=float))
    empirical_fail_rates = empirical_fail_rates[empirical_fail_rates > 0.0]

    bugs_grouped = {
        (str(pid), int(bid)): grp.reset_index(drop=True)
        for (pid, bid), grp in cands_df.groupby(["project", "bug_id"], sort=True)
    }
    eval_keys = [
        k for k in sorted(bugs_grouped.keys())
        if int(bugs_grouped[k]["is_pre_existing_trigger"].sum()) > 0
    ]
    budgets = tuple(float(b) for b in cfg["budgets"])
    n_boot = int(cfg["n_bootstrap"])
    seed = int(cfg["seed"])

    print(f"Loaded v2 candidates: {len(cands_df)} rows, {len(eval_keys)} pre-existing-trigger bugs", flush=True)

    print("\n=== TRACK 3A — TABLE A: STATIC_ONLY (Zero coverage, zero fix-patch R(c)) ===")
    real_static = _run_real_regime(bugs_grouped, eval_keys, False, budgets, n_boot, seed)
    for m, st in real_static["summary"].items():
        print(
            f"  {m:30s} | R@10%={st['recall_at_10pct']:.3f} R@25%={st['recall_at_25pct']:.3f} "
            f"R@50%={st['recall_at_50pct']:.3f} APFD={st['apfd']:.4f} APFDc={st['apfd_c']:.4f} TTFF={st['ttff_seconds']:.3f}s",
            flush=True,
        )

    print("\n=== TRACK 3A — TABLE B: STATIC_PLUS_COVERAGE (Matched coverage for ALL methods) ===")
    real_cov = _run_real_regime(bugs_grouped, eval_keys, True, budgets, n_boot, seed)
    for m, st in real_cov["summary"].items():
        print(
            f"  {m:30s} | R@10%={st['recall_at_10pct']:.3f} R@25%={st['recall_at_25pct']:.3f} "
            f"R@50%={st['recall_at_50pct']:.3f} APFD={st['apfd']:.4f} APFDc={st['apfd_c']:.4f} TTFF={st['ttff_seconds']:.3f}s",
            flush=True,
        )

    scenarios = [
        ("S0_clean_separation_ref", 0.10, False, None),
        ("S1_uniform_overlap_2pct", 0.02, True, None),
        ("S1_uniform_overlap_5pct", 0.05, True, None),
        ("S1_uniform_overlap_10pct", 0.10, True, None),
        ("S2_adversarial_fault_flaky_5pct", 0.05, True, float(cfg["sim_adversarial_fault_flaky_rate"])),
        ("S2_adversarial_fault_flaky_10pct", 0.10, True, float(cfg["sim_adversarial_fault_flaky_rate"])),
    ]
    sim_out: dict[str, object] = {}
    for sname, prev, allow_ff, ff_rate in scenarios:
        res = _run_sim_scenario(
            bugs_grouped=bugs_grouped,
            eval_keys=eval_keys,
            empirical_fail_rates=empirical_fail_rates,
            scenario_name=sname,
            flakiness_prevalence=prev,
            allow_flaky_fault_tests=allow_ff,
            fault_flaky_rate=ff_rate,
            seeds=[int(s) for s in cfg["sim_seeds"]],
            n_builds=int(cfg["sim_prior_builds"]),
            q_alpha=float(cfg["sim_q_prior_alpha"]),
            q_beta=float(cfg["sim_q_prior_beta"]),
            hist_true_fault_rate=float(cfg["sim_hist_true_fault_rate"]),
            hist_non_fault_rate=float(cfg["sim_hist_non_fault_rate"]),
            budgets=budgets,
            n_boot=n_boot,
        )
        sim_out[sname] = res
        print(
            f"\n=== [SIMULATED JOINT] {sname} (flaky_fault_overlap={res['flaky_fault_overlap_share']:.1%}) ===",
            flush=True,
        )
        for m, st in res["summary"].items():
            print(
                f"  {m:28s} | R@10%={st['recall_at_10pct']:.3f} R@25%={st['recall_at_25pct']:.3f} "
                f"APFDc={st['apfd_c']:.4f} TTFF={st['ttff_seconds']:.3f}s WastedFlaky={st['wasted_flaky_before_first_fault']:.3f}",
                flush=True,
            )
        if res["subset_flaky_fault_n_runs"] > 0:
            print(
                f"  [Flaky-fault subset n={res['subset_flaky_fault_n_runs']} runs] "
                f"mean ΔR@10%(damp-rel)={res['subset_flaky_fault_mean_delta_r10_damp_minus_rel']:+.4f}, "
                f"mean ΔTTFF(damp-rel)={res['subset_flaky_fault_mean_delta_ttff_damp_minus_rel']:+.4f}s",
                flush=True,
            )

    out_path = REPO_ROOT / "experiments" / "results" / "exp_p_002_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "dataset": cfg["dataset"],
                "config": cfg,
                "empirical_flakeflagger_nonzero_fail_rate_count": int(len(empirical_fail_rates)),
                "notes": {
                    "pointwise_classifier_disclosure": "PointwiseTestRanker uses LogisticRegression / HistGradientBoostingClassifier, NOT LambdaMART.",
                    "resample_unit_caveat": "Bug-level paired bootstrap (n=141 bugs across 5 repos) does NOT capture unobserved cross-repository variance.",
                    "simulation_disclosure": "All S0-S2 runs are [SIMULATED JOINT] per D-003.",
                },
                "exp_p_real_static_only": real_static,
                "exp_p_real_static_plus_coverage": real_cov,
                "exp_p_sim_002_scenarios": sim_out,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-P-002 & EXP-P-SIM-002 results -> {out_path}")


if __name__ == "__main__":
    main()

