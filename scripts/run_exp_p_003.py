"""Reproducible runner for EXP-P-003 (`T-021`): two-stage impact, diversity & tiered coverage.

Preserves `exp_p_001_results.json` and `exp_p_002_results.json` completely untouched.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.evaluation import evaluate_prioritization_order  # noqa: E402
from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats  # noqa: E402
from ml.test_ranking.two_stage import (  # noqa: E402
    CandidateArchRecord,
    affected_component_coverage_at_budget,
    classify_stage1_tier,
    rank_two_stage,
)


def _df_to_records(df: pd.DataFrame) -> tuple[list[CandidateArchRecord], frozenset[str]]:
    recs: list[CandidateArchRecord] = []
    universe: frozenset[str] = frozenset()
    for _, row in df.iterrows():
        cov = frozenset(json.loads(str(row["covered_impacted_prod_json"] or "[]")))
        if not universe:
            universe = frozenset(json.loads(str(row["impacted_prod_universe_json"] or "[]")))
        recs.append(
            CandidateArchRecord(
                test_name=str(row["test_class"]),
                duration_seconds=float(row["duration_seconds"]),
                static_relevance=float(row["static_relevance_v21"]),
                dist_all=int(row["dist_all"]),
                dist_syntax_only=int(row["dist_syntax_only"]),
                weakest_provenance=str(row["weakest_provenance"]),
                direct_method_call_hit=bool(int(row["direct_method_call_hit"])),
                direct_method_syntax_hit=bool(int(row["direct_method_syntax_hit"])),
                is_mirror_test=bool(int(row["is_mirror_test"])),
                co_change_count=int(row["co_change_count"]),
                co_change_jaccard=float(row["co_change_jaccard"]),
                is_d4j_relevant=bool(int(row["is_d4j_relevant"])),
                covered_impacted_prod=cov,
            )
        )
    return recs, universe


def _rank_flat_score(
    recs: list[CandidateArchRecord],
    score_fn,
    tie_break: str,
    seed: int,
) -> list[str]:
    rng = np.random.default_rng(seed)
    rand_map = {r.test_name: float(rng.random()) for r in recs}
    if tie_break == "duration":
        ordered = sorted(recs, key=lambda r: (-float(score_fn(r)), r.duration_seconds, r.test_name))
    else:
        ordered = sorted(recs, key=lambda r: (-float(score_fn(r)), rand_map[r.test_name], r.test_name))
    return [r.test_name for r in ordered]


def _eval_order(
    ordered: list[str],
    dur_by_test: dict[str, float],
    cov_by_test: dict[str, frozenset[str]],
    universe: frozenset[str],
    fault_tests: set[str],
    budgets: tuple[float, ...],
) -> dict[str, float | int | None]:
    durs = [dur_by_test[t] for t in ordered]
    ms = evaluate_prioritization_order(ordered, durs, fault_tests, budgets=budgets)
    for b in budgets:
        pct = int(round(b * 100))
        ms[f"comp_cov_at_{pct}pct"] = affected_component_coverage_at_budget(
            ordered, durs, cov_by_test, universe, b
        )
    return ms


def _mean_metrics(items: list[dict[str, float | int | None]]) -> dict[str, float]:
    keys = items[0].keys()
    return {
        mk: float(np.nanmean([float(it[mk]) for it in items if it[mk] is not None]))
        for mk in keys
    }


def _aggregate_views(
    per_bug: dict[str, list[dict[str, float | int | None]]],
    eval_keys: list[tuple[str, int]],
    multi_method_mask: list[bool],
    multi_class_mask: list[bool],
) -> dict[str, object]:
    """Compute pooled, 5-project macro, Lang, non-Lang, per-project, and multi-change views."""
    projects = sorted({k[0] for k in eval_keys})
    metric_keys = [
        "recall_at_10pct",
        "recall_at_25pct",
        "recall_at_50pct",
        "apfd",
        "apfd_c",
        "ndcg_at_10",
        "ttff_seconds",
        "comp_cov_at_10pct",
        "comp_cov_at_25pct",
        "comp_cov_at_50pct",
    ]
    out: dict[str, object] = {}
    for mname, items in per_bug.items():
        pooled = {mk: float(np.nanmean([float(it[mk]) for it in items if it[mk] is not None])) for mk in metric_keys}
        per_proj: dict[str, dict[str, float]] = {}
        for pid in projects:
            idxs = [i for i, k in enumerate(eval_keys) if k[0] == pid]
            per_proj[pid] = {
                mk: float(np.nanmean([float(items[i][mk]) for i in idxs if items[i][mk] is not None]))
                for mk in metric_keys
            }
        macro_5 = {mk: float(np.mean([per_proj[pid][mk] for pid in projects])) for mk in metric_keys}
        lang_idxs = [i for i, k in enumerate(eval_keys) if k[0] == "Lang"]
        non_lang_idxs = [i for i, k in enumerate(eval_keys) if k[0] != "Lang"]
        mm_idxs = [i for i, flag in enumerate(multi_method_mask) if flag]
        mc_idxs = [i for i, flag in enumerate(multi_class_mask) if flag]

        def _slice(idxs: list[int]) -> dict[str, float]:
            if not idxs:
                return {}
            return {
                mk: float(np.nanmean([float(items[i][mk]) for i in idxs if items[i][mk] is not None]))
                for mk in metric_keys
            }

        out[mname] = {
            "pooled_141": pooled,
            "macro_5_projects": macro_5,
            "lang_only": _slice(lang_idxs),
            "non_lang": _slice(non_lang_idxs),
            "multi_method": _slice(mm_idxs),
            "multi_class": _slice(mc_idxs),
            "per_project": per_proj,
        }
    return out


def _stage1_diagnostics(
    bugs_data: dict[tuple[str, int], tuple[list[CandidateArchRecord], frozenset[str], set[str]]],
    eval_keys: list[tuple[str, int]],
    hop_limits: list[int],
) -> list[dict[str, object]]:
    """Measure Stage-1 recall, non-trigger noise, candidate size, cost, and fallback rescues."""
    rows: list[dict[str, object]] = []
    configs = [
        ("syntax_only", False, False),
        ("syntax_plus_inferred", True, False),
        ("syntax_plus_inferred_plus_cochange", True, True),
    ]
    for h in hop_limits:
        for mode_label, inc_inf, inc_co in configs:
            tot_trig = 0
            cap_trig = 0
            tot_non = 0
            cap_non = 0
            sizes: list[int] = []
            suite_sizes: list[int] = []
            cand_costs: list[float] = []
            suite_costs: list[float] = []
            for k in eval_keys:
                recs, _, fault_tests = bugs_data[k]
                suite_sizes.append(len(recs))
                s_cost = sum(r.duration_seconds for r in recs)
                suite_costs.append(s_cost)
                s1_cnt = 0
                s1_cost = 0.0
                for r in recs:
                    tier, _, _ = classify_stage1_tier(
                        r,
                        max_hops=h,
                        include_inferred=inc_inf,
                        include_co_change=inc_co,
                        coverage_mode="none",
                    )
                    in_s1 = tier <= (3 if inc_co else 2)
                    is_t = r.test_name in fault_tests
                    if is_t:
                        tot_trig += 1
                        if in_s1:
                            cap_trig += 1
                    else:
                        tot_non += 1
                        if in_s1:
                            cap_non += 1
                    if in_s1:
                        s1_cnt += 1
                        s1_cost += r.duration_seconds
                sizes.append(s1_cnt)
                cand_costs.append(s1_cost)

            prec = cap_trig / max(cap_trig + cap_non, 1)
            rows.append(
                {
                    "max_hops": h,
                    "stage1_mode": mode_label,
                    "total_triggers": tot_trig,
                    "captured_triggers": cap_trig,
                    "fallback_rescued_triggers": tot_trig - cap_trig,
                    "trigger_recall": round(cap_trig / max(tot_trig, 1), 4),
                    "total_non_triggers": tot_non,
                    "captured_non_triggers": cap_non,
                    "non_trigger_noise_rate": round(cap_non / max(tot_non, 1), 4),
                    "stage1_precision": round(prec, 4),
                    "mean_candidate_set_size": round(float(np.mean(sizes)), 2),
                    "mean_suite_size": round(float(np.mean(suite_sizes)), 2),
                    "mean_candidate_suite_fraction": round(float(np.mean(np.array(sizes) / np.array(suite_sizes))), 4),
                    "mean_candidate_cost_seconds": round(float(np.mean(cand_costs)), 3),
                    "mean_candidate_cost_fraction": round(float(np.mean(np.array(cand_costs) / np.array(suite_costs))), 4),
                }
            )
    return rows


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_p_003.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    df = pd.read_parquet(d4j_dir / "traces" / "prioritization_candidates_v3.parquet")

    bugs_data: dict[tuple[str, int], tuple[list[CandidateArchRecord], frozenset[str], set[str]]] = {}
    mm_by_key: dict[tuple[str, int], bool] = {}
    mc_by_key: dict[tuple[str, int], bool] = {}
    for (pid, bid), grp in df.groupby(["project", "bug_id"], sort=True):
        key = (str(pid), int(bid))
        fault_tests = set(grp.loc[grp["is_pre_existing_trigger"] == 1, "test_class"].astype(str))
        if not fault_tests:
            continue
        recs, universe = _df_to_records(grp.reset_index(drop=True))
        bugs_data[key] = (recs, universe, fault_tests)
        mm_by_key[key] = int(grp["num_changed_methods"].iloc[0]) > 1
        mc_by_key[key] = int(grp["num_changed_classes"].iloc[0]) > 1

    eval_keys = sorted(bugs_data.keys())
    mm_mask = [mm_by_key[k] for k in eval_keys]
    mc_mask = [mc_by_key[k] for k in eval_keys]
    mm_dist: dict[str, int] = {}
    mc_dist: dict[str, int] = {}
    for k in eval_keys:
        if mm_by_key[k]:
            mm_dist[k[0]] = mm_dist.get(k[0], 0) + 1
        if mc_by_key[k]:
            mc_dist[k[0]] = mc_dist.get(k[0], 0) + 1

    budgets = tuple(float(b) for b in cfg["budgets"])
    rand_seeds = [int(s) for s in cfg["random_tie_seeds"]]
    hop_limits = [int(h) for h in cfg["hop_limits"]]
    n_boot = int(cfg["n_bootstrap"])
    seed = int(cfg["seed"])

    print(
        f"Loaded v3: {len(df)} pairs, {len(eval_keys)} bugs "
        f"(Lang={sum(1 for k in eval_keys if k[0]=='Lang')}, "
        f"non-Lang={sum(1 for k in eval_keys if k[0]!='Lang')}, "
        f"multi-method={sum(mm_mask)} {mm_dist}, "
        f"multi-class={sum(mc_mask)} {mc_dist})",
        flush=True,
    )

    # 1. Stage-1 recall/noise/size/cost table across hops 1..4
    s1_diag = _stage1_diagnostics(bugs_data, eval_keys, hop_limits)
    print("\n=== STAGE-1 DIAGNOSTICS (Hops 1..4) ===")
    for row in s1_diag:
        print(
            f"  h={row['max_hops']} {row['stage1_mode']:34s} | "
            f"Rec={row['trigger_recall']:.3f} ({row['captured_triggers']}/{row['total_triggers']}, rescued={row['fallback_rescued_triggers']}) "
            f"Noise={row['non_trigger_noise_rate']:.3f} Prec={row['stage1_precision']:.3f} "
            f"Size={row['mean_candidate_set_size']:.1f}/{row['mean_suite_size']:.1f} ({row['mean_candidate_suite_fraction']:.1%}) "
            f"Cost={row['mean_candidate_cost_seconds']:.2f}s ({row['mean_candidate_cost_fraction']:.1%})",
            flush=True,
        )

    # 2. Full ranking evaluation (all methods keep fallback tiers — zero silent discards!)
    per_bug: dict[str, list[dict[str, float | int | None]]] = {}

    def _run_method(name: str, builder_fn, use_rand_avg: bool = False) -> None:
        items: list[dict[str, float | int | None]] = []
        for k in eval_keys:
            recs, universe, fault_tests = bugs_data[k]
            dur_by_test = {r.test_name: r.duration_seconds for r in recs}
            cov_by_test = {r.test_name: r.covered_impacted_prod for r in recs}
            if use_rand_avg:
                s_items = [
                    _eval_order(builder_fn(recs, s), dur_by_test, cov_by_test, universe, fault_tests, budgets)
                    for s in rand_seeds
                ]
                items.append(_mean_metrics(s_items))
            else:
                ordered = builder_fn(recs, seed)
                items.append(_eval_order(ordered, dur_by_test, cov_by_test, universe, fault_tests, budgets))
        per_bug[name] = items

    # Flat baselines
    _run_method("flat_random", lambda recs, s: _rank_flat_score(recs, lambda _r: 0.0, "random", s), use_rand_avg=True)
    _run_method("flat_relevance_v21_random_tie", lambda recs, s: _rank_flat_score(recs, lambda r: r.static_relevance, "random", s), use_rand_avg=True)
    _run_method("flat_relevance_v21_dur_tie", lambda recs, s: _rank_flat_score(recs, lambda r: r.static_relevance, "duration", s))
    _run_method(
        "flat_dampened_v21_dur_tie",
        lambda recs, s: _rank_flat_score(
            recs,
            lambda r: r.static_relevance / (1.0 + math.log1p(max(r.duration_seconds, 0.0))),
            "duration",
            s,
        ),
    )

    # Two-stage sweep across hops 1..4 (random-tie and duration-tie, syntax_only vs +inferred vs +cochange, ordinary vs diverse)
    for h in hop_limits:
        _run_method(
            f"two_stage_h{h}_syntax_only_dur",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=False, include_co_change=False, stage2_mode="ordinary", tie_break="duration", seed=s)
            ],
        )
        _run_method(
            f"two_stage_h{h}_ordinary_random_tie",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=True, include_co_change=False, stage2_mode="ordinary", tie_break="random", seed=s)
            ],
            use_rand_avg=True,
        )
        _run_method(
            f"two_stage_h{h}_ordinary_dur_tie",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=True, include_co_change=False, stage2_mode="ordinary", tie_break="duration", seed=s)
            ],
        )
        _run_method(
            f"two_stage_h{h}_diverse_pool_random_tie",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=True, include_co_change=False, stage2_mode="diverse_stage1_pool", tie_break="random", seed=s)
            ],
            use_rand_avg=True,
        )
        _run_method(
            f"two_stage_h{h}_diverse_pool_dur_tie",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=True, include_co_change=False, stage2_mode="diverse_stage1_pool", tie_break="duration", seed=s)
            ],
        )
        _run_method(
            f"two_stage_h{h}_diverse_tier_dur_tie",
            lambda recs, s, h=h: [
                d.test_name for d in rank_two_stage(recs, max_hops=h, include_inferred=True, include_co_change=False, stage2_mode="diverse_within_tier", tie_break="duration", seed=s)
            ],
        )

    # Separate co-change ablation at default h=2 (never mixed into structural tiers!)
    _run_method(
        "two_stage_h2_plus_cochange_dur_tie",
        lambda recs, s: [
            d.test_name for d in rank_two_stage(recs, max_hops=2, include_inferred=True, include_co_change=True, stage2_mode="ordinary", tie_break="duration", seed=s)
        ],
    )
    _run_method(
        "two_stage_h2_plus_cochange_random_tie",
        lambda recs, s: [
            d.test_name for d in rank_two_stage(recs, max_hops=2, include_inferred=True, include_co_change=True, stage2_mode="ordinary", tie_break="random", seed=s)
        ],
        use_rand_avg=True,
    )

    # Tiered coverage fusion vs deprecated max-fusion reference (to check Cli regression!)
    _run_method("flat_cov_only_dur_tie", lambda recs, s: _rank_flat_score(recs, lambda r: 1.0 if r.is_d4j_relevant else 0.0, "duration", s))
    _run_method(
        "deprecated_max_fusion_ref_dur_tie",
        lambda recs, s: _rank_flat_score(
            recs,
            lambda r: max(r.static_relevance, 0.85 if r.is_d4j_relevant else 0.0),
            "duration",
            s,
        ),
    )
    _run_method(
        "tiered_cov_before_mirror_h2_dur_tie",
        lambda recs, s: [
            d.test_name for d in rank_two_stage(recs, max_hops=2, include_inferred=True, coverage_mode="tiered_before_mirror", stage2_mode="ordinary", tie_break="duration", seed=s)
        ],
    )
    _run_method(
        "tiered_cov_after_mirror_h2_dur_tie",
        lambda recs, s: [
            d.test_name for d in rank_two_stage(recs, max_hops=2, include_inferred=True, coverage_mode="tiered_after_mirror", stage2_mode="ordinary", tie_break="duration", seed=s)
        ],
    )
    _run_method(
        "tiered_cov_after_mirror_h2_random_tie",
        lambda recs, s: [
            d.test_name for d in rank_two_stage(recs, max_hops=2, include_inferred=True, coverage_mode="tiered_after_mirror", stage2_mode="ordinary", tie_break="random", seed=s)
        ],
        use_rand_avg=True,
    )

    views = _aggregate_views(per_bug, eval_keys, mm_mask, mc_mask)

    # Paired statistical comparisons (Holm-Bonferroni corrected within each metric family)
    comparisons = [
        ("two_stage_h2_ordinary_random_tie", "flat_relevance_v21_random_tie"),
        ("two_stage_h2_ordinary_dur_tie", "flat_relevance_v21_dur_tie"),
        ("two_stage_h2_diverse_pool_dur_tie", "two_stage_h2_ordinary_dur_tie"),
        ("two_stage_h2_diverse_pool_random_tie", "two_stage_h2_ordinary_random_tie"),
        ("two_stage_h2_diverse_tier_dur_tie", "two_stage_h2_ordinary_dur_tie"),
        ("two_stage_h2_plus_cochange_dur_tie", "two_stage_h2_ordinary_dur_tie"),
        ("two_stage_h2_ordinary_dur_tie", "two_stage_h2_syntax_only_dur"),
        ("tiered_cov_after_mirror_h2_dur_tie", "two_stage_h2_ordinary_dur_tie"),
        ("tiered_cov_after_mirror_h2_dur_tie", "deprecated_max_fusion_ref_dur_tie"),
        ("tiered_cov_after_mirror_h2_dur_tie", "flat_cov_only_dur_tie"),
    ]
    paired_out: dict[str, dict[str, dict[str, object]]] = {}
    for metric_key in ("recall_at_10pct", "apfd_c", "ttff_seconds", "comp_cov_at_10pct"):
        raw_ps: list[float | None] = []
        entries: list[tuple[str, dict[str, object]]] = []
        for cand_m, ref_m in comparisons:
            va = [float(it[metric_key]) if it[metric_key] is not None else np.nan for it in per_bug[cand_m]]
            vb = [float(it[metric_key]) if it[metric_key] is not None else np.nan for it in per_bug[ref_m]]
            st = paired_comparison_stats(va, vb, n_boot=n_boot, seed=seed, resample_unit="bug_instance")
            raw_ps.append(st["wilcoxon_p"])  # type: ignore[arg-type]
            entries.append((f"{cand_m}_vs_{ref_m}", st))
        paired_out[metric_key] = {}
        for (lbl, st), ap in zip(entries, holm_bonferroni_adjust(raw_ps)):
            st["wilcoxon_p_holm"] = ap
            paired_out[metric_key][lbl] = st

    # Compact console summary of headline methods
    print("\n=== EXP-P-003 HEADLINE SUMMARY (R@10%: Pooled / Macro5 / Lang / non-Lang / CompCov@10%) ===")
    headline = [
        "flat_random",
        "flat_relevance_v21_random_tie",
        "flat_relevance_v21_dur_tie",
        "flat_dampened_v21_dur_tie",
        "two_stage_h1_ordinary_dur_tie",
        "two_stage_h2_syntax_only_dur",
        "two_stage_h2_ordinary_random_tie",
        "two_stage_h2_ordinary_dur_tie",
        "two_stage_h2_diverse_pool_random_tie",
        "two_stage_h2_diverse_pool_dur_tie",
        "two_stage_h2_diverse_tier_dur_tie",
        "two_stage_h2_plus_cochange_dur_tie",
        "two_stage_h3_ordinary_dur_tie",
        "two_stage_h4_ordinary_dur_tie",
        "flat_cov_only_dur_tie",
        "deprecated_max_fusion_ref_dur_tie",
        "tiered_cov_before_mirror_h2_dur_tie",
        "tiered_cov_after_mirror_h2_dur_tie",
        "tiered_cov_after_mirror_h2_random_tie",
    ]
    for m in headline:
        v = views[m]
        print(
            f"  {m:39s} | P={v['pooled_141']['recall_at_10pct']:.3f} "
            f"M5={v['macro_5_projects']['recall_at_10pct']:.3f} "
            f"Lang={v['lang_only']['recall_at_10pct']:.3f} "
            f"nonL={v['non_lang']['recall_at_10pct']:.3f} "
            f"APFDc={v['pooled_141']['apfd_c']:.4f} "
            f"CC10={v['pooled_141']['comp_cov_at_10pct']:.3f} "
            f"Cli={v['per_project']['Cli']['recall_at_10pct']:.3f}",
            flush=True,
        )

    out_path = REPO_ROOT / "experiments" / "results" / "exp_p_003_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "dataset": cfg["dataset"],
                "config": cfg,
                "sample_sizes": {
                    "total_candidate_pairs": int(len(df)),
                    "total_pre_existing_trigger_bugs": int(len(eval_keys)),
                    "by_project": {pid: sum(1 for k in eval_keys if k[0] == pid) for pid in sorted({k[0] for k in eval_keys})},
                    "lang_count": sum(1 for k in eval_keys if k[0] == "Lang"),
                    "non_lang_count": sum(1 for k in eval_keys if k[0] != "Lang"),
                    "multi_method_count": sum(mm_mask),
                    "multi_method_by_project": mm_dist,
                    "multi_class_count": sum(mc_mask),
                    "multi_class_by_project": mc_dist,
                },
                "caveats": {
                    "resample_unit": "Bug-level paired bootstrap (n=141 across 5 repos) does NOT capture unobserved cross-repository variance.",
                    "localization_oracle": "Changed classes/methods derive from minimized_patch old_line_range on pre-fix bug_sha.",
                    "small_multi_subsets": "Multi-class subset is small (interpret cautiously as exploratory only).",
                    "deprecated_max_fusion": "Included solely as read-only comparison against Cli regression.",
                },
                "stage1_diagnostics": s1_diag,
                "methods": views,
                "paired_tests_holm": paired_out,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-P-003 results -> {out_path}")


if __name__ == "__main__":
    main()

