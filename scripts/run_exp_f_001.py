"""CLI runner for EXP-F-001 (`T-023`) — NOT EXECUTED until protocol approval.

Writes strictly to `experiments/results/exp_f_001_results.json`.
Preserves ALL existing EXP-P, EXP-Q, and EXP-R artifacts untouched.
"""

from __future__ import annotations

import argparse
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
from benchmark.evaluation.exp_f_001_harness import (  # noqa: E402
    BugScenarioData,
    adjust_family_p_values,
    compute_triage_macro_metrics,
    evaluate_episode_policy,
    paired_policy_summary,
    simulate_bug_episode,
    tune_lopo_p4_thresholds,
)
from benchmark.flakeflagger.loader import load_flakeflagger_dataset  # noqa: E402
from ml.failure_analysis.triage import PolicyConfig  # noqa: E402
from ml.test_ranking.two_stage import CandidateArchRecord  # noqa: E402


def _load_bugs() -> list[BugScenarioData]:
    d4j_dir = resolve_defects4j_dir()
    df = pd.read_parquet(d4j_dir / "traces" / "prioritization_candidates_v3.parquet")
    bugs: list[BugScenarioData] = []
    for (pid, bid), grp in df.groupby(["project", "bug_id"], sort=True):
        faults = frozenset(grp.loc[grp["is_pre_existing_trigger"] == 1, "test_class"].astype(str))
        if not faults:
            continue
        recs = tuple(
            CandidateArchRecord(
                test_name=str(r["test_class"]),
                duration_seconds=float(r["duration_seconds"]),
                static_relevance=float(r["static_relevance_v21"]),
                dist_all=int(r["dist_all"]),
                dist_syntax_only=int(r["dist_syntax_only"]),
                weakest_provenance=str(r["weakest_provenance"]),
                direct_method_call_hit=bool(int(r["direct_method_call_hit"])),
                direct_method_syntax_hit=bool(int(r["direct_method_syntax_hit"])),
                is_mirror_test=bool(int(r["is_mirror_test"])),
                co_change_count=int(r["co_change_count"]),
                co_change_jaccard=float(r["co_change_jaccard"]),
                is_d4j_relevant=bool(int(r["is_d4j_relevant"])),
                covered_impacted_prod=frozenset(json.loads(str(r["covered_impacted_prod_json"] or "[]"))),
            )
            for _, r in grp.iterrows()
        )
        bugs.append(BugScenarioData(project=str(pid), bug_id=int(bid), candidates=recs, fault_tests=faults))
    return bugs


def main() -> None:
    parser = argparse.ArgumentParser(description="EXP-F-001 runner (requires explicit execution flag).")
    parser.add_argument(
        "--approved-full-run",
        action="store_true",
        help="Explicit safeguard preventing accidental execution before protocol approval.",
    )
    args = parser.parse_args()
    if not args.approved_full_run:
        print("Safeguard: EXP-F-001 execution is gated. Pass --approved-full-run only after review approval.")
        return

    cfg = yaml.safe_load((REPO_ROOT / "experiments" / "configurations" / "exp_f_001.yaml").read_text(encoding="utf-8"))
    bugs = _load_bugs()
    projects = sorted({b.project for b in bugs})
    ff = load_flakeflagger_dataset(feature_set="full", include_empirical_rates=True)
    flaky_rows = ff.dataframe[ff.dataframe["flaky"] == 1]
    emp_rates = (1.0 - flaky_rows["empirical_pass_rate"].dropna().to_numpy(dtype=float))
    emp_rates = emp_rates[emp_rates > 0.0]

    fixed = cfg["fixed_parameters"]
    grids = cfg["lopo_tuned_grids"]
    seeds = [int(s) for s in cfg["seeds"]]
    metric_keys = (
        "fault_detection_rate",
        "ttfd_seconds",
        "wasted_flaky_alerts",
        "false_suppression_rate",
        "missed_regression",
        "num_reruns",
        "rerun_cost_seconds",
        "rerun_cost_frac",
        "total_cost_frac",
    )

    out_scenarios: dict[str, object] = {}
    for sc in cfg["scenarios"]:
        # Pre-generate identical reproducible episodes per (bug, seed) for strict paired evaluation
        ep_map = {
            (b.project, b.bug_id): [
                simulate_bug_episode(b, sc, emp_rates, seed=s + b.bug_id * 100, n_prior_builds=int(cfg["n_prior_builds"]))
                for s in seeds
            ]
            for b in bugs
        }
        # Strict LOPO threshold tuning per held-out project (budget=0.25, rerun_cap=0.10 reference)
        lopo_thresholds = {
            hp: tune_lopo_p4_thresholds(
                train_bugs=[b for b in bugs if b.project != hp],
                train_episodes_by_bug=ep_map,
                p_flaky_grid=grids["rerun_p_flaky_threshold"],
                uncertainty_grid=grids["rerun_uncertainty_threshold"],
                primary_budget_frac=0.25,
                rerun_budget_frac=0.10,
                prior_strength_kappa=float(fixed["prior_strength_kappa"]),
                recency_decay=float(fixed["recency_decay"]),
                global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                held_out_project=hp,
            )
            for hp in projects
        }

        sc_res: dict[str, object] = {"lopo_thresholds_by_project": {k: list(v) for k, v in lopo_thresholds.items()}, "budgets": {}}
        for pb in (0.10, 0.25, 0.50):
            for rb in (0.00, 0.05, 0.10, 0.20):
                bkey = f"primary_{int(pb*100)}_rerun_{int(rb*100)}"
                policies = [
                    "P0_ordinary_no_reliability",
                    "P1_punitive_iq_no_rerun",
                    "P2_nonpunitive_flag_no_rerun",
                    "P3_rerun_all_capped",
                    "P4_selective_rerun_calibrated",
                    "P5_combined_twostage_nonpunitive",
                ]
                per_bug_seed_means: dict[str, list[dict[str, float]]] = {p: [] for p in policies}
                per_seed_means: dict[str, dict[int, list[float]]] = {p: {s: [] for s in seeds} for p in policies}
                triage_pairs_all: dict[str, list[tuple[str, str, float]]] = {p: [] for p in policies}

                for b in bugs:
                    p_thr, u_thr = lopo_thresholds[b.project]
                    for p in policies:
                        pcfg = PolicyConfig(
                            policy_name="P3_rerun_all" if p == "P3_rerun_all_capped" else p,
                            rerun_p_flaky_threshold=p_thr,
                            rerun_uncertainty_threshold=u_thr,
                            flaky_flag_threshold=float(fixed["flaky_flag_threshold"]),
                            k_max_reruns=int(fixed["k_max_reruns"]),
                            canary_min_observed_exec=int(fixed["canary_min_observed_exec"]),
                            canary_min_observed_fails=int(fixed["canary_min_observed_fails"]),
                            canary_fail_rate_trigger=float(fixed["canary_fail_rate_trigger"]),
                            use_canary_probe=p.startswith(("P4_", "P5_")),
                            uncapped_reruns=False,
                        )
                        seed_ms = []
                        for s, ep in zip(seeds, ep_map[(b.project, b.bug_id)]):
                            m = evaluate_episode_policy(
                                b, ep, pcfg, pb, rb,
                                prior_strength_kappa=float(fixed["prior_strength_kappa"]),
                                recency_decay=float(fixed["recency_decay"]),
                                global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                                seed=s,
                            )
                            seed_ms.append(m)
                            per_seed_means[p][s].append(float(m["wasted_flaky_alerts"]))
                            triage_pairs_all[p].extend(m["triage_pairs"])  # type: ignore[arg-type]
                        per_bug_seed_means[p].append({mk: float(np.mean([sm[mk] for sm in seed_ms])) for mk in metric_keys})

                pol_out: dict[str, object] = {}
                for p in policies:
                    items = per_bug_seed_means[p]
                    by_proj = {
                        pid: {mk: float(np.mean([items[i][mk] for i, b in enumerate(bugs) if b.project == pid])) for mk in metric_keys}
                        for pid in projects
                    }
                    seed_wf = [float(np.mean(per_seed_means[p][s])) for s in seeds]
                    pol_out[p] = {
                        "pooled_bug_mean": {mk: float(np.mean([it[mk] for it in items])) for mk in metric_keys},
                        "macro_5_projects": {mk: float(np.mean([by_proj[pid][mk] for pid in projects])) for mk in metric_keys},
                        "per_project": by_proj,
                        "seed_wasted_flaky_iqr": [float(np.quantile(seed_wf, 0.25)), float(np.median(seed_wf)), float(np.quantile(seed_wf, 0.75))],
                        "triage_quality": compute_triage_macro_metrics(triage_pairs_all[p]),
                    }
                # Paired Holm comparisons for P4 vs P0/P1/P2/P3 on WastedFlaky & FalseSuppression
                paired_wf = {}
                raw_ps = []
                refs = ["P0_ordinary_no_reliability", "P1_punitive_iq_no_rerun", "P2_nonpunitive_flag_no_rerun", "P3_rerun_all_capped"]
                for rname in refs:
                    st = paired_policy_summary(
                        [it["wasted_flaky_alerts"] for it in per_bug_seed_means["P4_selective_rerun_calibrated"]],
                        [it["wasted_flaky_alerts"] for it in per_bug_seed_means[rname]],
                        n_boot=int(cfg["n_bootstrap"]),
                        seed=seeds[0],
                    )
                    paired_wf[f"P4_vs_{rname}"] = st
                    raw_ps.append(st["wilcoxon_p"])  # type: ignore[arg-type]
                for rname, ap in zip(refs, adjust_family_p_values(raw_ps)):
                    paired_wf[f"P4_vs_{rname}"]["wilcoxon_p_holm"] = ap
                sc_res["budgets"][bkey] = {"policies": pol_out, "paired_wasted_flaky_holm": paired_wf}
        out_scenarios[sc] = sc_res

    out_path = REPO_ROOT / "experiments" / "results" / "exp_f_001_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": "EXP-F-001",
                "is_simulated": True,
                "statistical_independence_note": cfg["statistical_independence_note"],
                "config": cfg,
                "scenarios": out_scenarios,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved EXP-F-001 results -> {out_path}")


if __name__ == "__main__":
    main()
