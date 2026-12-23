"""Reproducible runner for EXP-Q-002 (`T-019`): nested calibration & sequential Beta-Binomial Q(t).

Preserves `experiments/results/exp_q_001_results.json` completely untouched.
Track A: Real FlakeFlagger (`22,236` tests, `24` projects, strict 5-fold `GroupKFold`),
         evaluating `none`, `sigmoid`, `isotonic`, and `temperature` scaling across
         `static`, `static_plus_churn`, and `full` feature sets with project-level paired
         Wilcoxon/bootstrap/Holm tests (`n=24` projects, avoiding pseudoreplication).
Track B: `[SIMULATED SEQUENTIAL]` Bernoulli streams drawn from FlakeFlagger's REAL
         per-test `test_results.csv` empirical failure rates comparing `Beta(1,1)`,
         leak-free train-fold base-rate prior, and cold-start unseen-project ML prior.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import beta as beta_dist
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.flakeflagger.loader import load_flakeflagger_dataset  # noqa: E402
from ml.common.metrics import (  # noqa: E402
    adaptive_expected_calibration_error,
    brier_skill_score,
    expected_calibration_error,
    safe_log_loss,
)
from ml.common.stats import holm_bonferroni_adjust, paired_comparison_stats  # noqa: E402
from ml.test_reliability.pipeline import run_group_cv_benchmark  # noqa: E402


def _per_project_metrics(
    y_true: np.ndarray,
    probs: np.ndarray,
    groups: np.ndarray,
    train_prior_by_test_idx: np.ndarray,
) -> dict[str, dict[str, float]]:
    """Compute calibration & ranking metrics inside each unseen project individually."""
    out: dict[str, dict[str, float]] = {}
    for pid in sorted(np.unique(groups).tolist()):
        mask = groups == pid
        yt = y_true[mask]
        yp = probs[mask]
        ref = train_prior_by_test_idx[mask]
        has_both = len(np.unique(yt)) == 2
        out[pid] = {
            "n_tests": float(len(yt)),
            "n_flaky": float(yt.sum()),
            "pos_rate": float(yt.mean()),
            "pr_auc": float(average_precision_score(yt, yp)) if has_both else float("nan"),
            "roc_auc": float(roc_auc_score(yt, yp)) if has_both else float("nan"),
            "brier_score": float(brier_score_loss(yt, yp)),
            "brier_skill_score": brier_skill_score(yt, yp, ref),
            "log_loss": safe_log_loss(yt, yp),
            "ece": expected_calibration_error(yt, yp, n_bins=10),
            "adaptive_ece": adaptive_expected_calibration_error(yt, yp, n_bins=10),
        }
    return out


def _macro_project_summary(per_proj: dict[str, dict[str, float]]) -> dict[str, float]:
    keys = ("pr_auc", "roc_auc", "brier_score", "brier_skill_score", "log_loss", "ece", "adaptive_ece")
    summary: dict[str, float] = {}
    for k in keys:
        vals = [d[k] for d in per_proj.values() if not np.isnan(d[k])]
        summary[f"proj_macro_{k}"] = float(np.mean(vals)) if vals else float("nan")
        summary[f"proj_n_{k}"] = float(len(vals))
    return summary


def _run_sequential_simulation(
    p_emp: np.ndarray,
    is_flaky: np.ndarray,
    ml_prior: np.ndarray,
    train_base_rate: np.ndarray,
    horizons: list[int],
    kappas: list[int],
    seeds: list[int],
    ci_level: float,
) -> dict[str, object]:
    """[SIMULATED SEQUENTIAL] Beta-Binomial updating over real FlakeFlagger empirical rates."""
    tail = 0.5 * (1.0 - ci_level)
    valid = np.isfinite(p_emp) & np.isfinite(ml_prior) & np.isfinite(train_base_rate)
    p_true = np.clip(p_emp[valid], 0.0, 1.0)
    flaky_mask = is_flaky[valid].astype(bool)
    p0_ml = np.clip(ml_prior[valid], 1e-4, 1.0 - 1e-4)
    p0_base = np.clip(train_base_rate[valid], 1e-4, 1.0 - 1e-4)
    q_true = 1.0 - p_true

    results: dict[str, object] = {
        "is_simulated": True,
        "simulation_disclosure": (
            "[SIMULATED SEQUENTIAL] Bernoulli draws use exact per-test empirical failure rates "
            "from FlakeFlagger test_results.csv; FlakeFlagger has no chronological CI build sequence."
        ),
        "n_tests_evaluated": int(len(p_true)),
        "n_flaky_tests_evaluated": int(flaky_mask.sum()),
        "ci_level": ci_level,
        "by_kappa": {},
    }

    for kappa in kappas:
        prior_specs = {
            "uninformative_uniform": (np.full(len(p_true), 1.0), np.full(len(p_true), 1.0)),
            "global_train_base_rate": (kappa * (1.0 - p0_base), kappa * p0_base),
            "cold_start_ml_prior": (kappa * (1.0 - p0_ml), kappa * p0_ml),
        }
        k_out: dict[str, list[dict[str, float]]] = {}
        for pname, (a0, b0) in prior_specs.items():
            rows_h: list[dict[str, float]] = []
            for n_obs in horizons:
                briers, maes, cov_all, cov_flaky, widths, false_conf = [], [], [], [], [], []
                for s in seeds:
                    if n_obs == 0:
                        k_fail = np.zeros(len(p_true), dtype=float)
                    else:
                        rng = np.random.default_rng(s + kappa * 100 + n_obs * 1000)
                        k_fail = rng.binomial(n_obs, p_true).astype(float)
                    alpha_post = a0 + (n_obs - k_fail)
                    beta_post = b0 + k_fail
                    q_post = alpha_post / (alpha_post + beta_post)
                    q_lo = beta_dist.ppf(tail, alpha_post, beta_post)
                    q_hi = beta_dist.ppf(1.0 - tail, alpha_post, beta_post)

                    briers.append(float(np.mean((q_post - q_true) ** 2)))
                    maes.append(float(np.mean(np.abs(q_post - q_true))))
                    covered = (q_true >= q_lo) & (q_true <= q_hi)
                    cov_all.append(float(np.mean(covered)))
                    cov_flaky.append(float(np.mean(covered[flaky_mask])))
                    widths.append(float(np.mean(q_hi - q_lo)))
                    false_conf.append(float(np.mean(q_lo[flaky_mask] > 0.95)))

                rows_h.append(
                    {
                        "n_obs": float(n_obs),
                        "brier_vs_emp_q": float(np.mean(briers)),
                        "mae_vs_emp_q": float(np.mean(maes)),
                        "ci_coverage_all": float(np.mean(cov_all)),
                        "ci_coverage_flaky": float(np.mean(cov_flaky)),
                        "mean_ci_width": float(np.mean(widths)),
                        "flaky_false_confident_q_lo_gt_095": float(np.mean(false_conf)),
                    }
                )
            k_out[pname] = rows_h
        results["by_kappa"][f"kappa_{kappa}"] = k_out

    return results


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_q_002.yaml").read_text(encoding="utf-8")
    )
    n_splits = int(cfg["n_splits"])
    seed = int(cfg["seed"])
    n_boot = int(cfg["n_bootstrap"])

    # Precompute leak-free training-fold prevalence for every sample index (reference for BSS & Track B)
    ds_full = load_flakeflagger_dataset(feature_set="full", include_empirical_rates=True)
    y_all = ds_full.y.to_numpy(dtype=int)
    grp_all = ds_full.groups.to_numpy(dtype=str)
    train_prior_vec = np.zeros(len(y_all), dtype=float)
    for tr_idx, te_idx in GroupKFold(n_splits=n_splits).split(ds_full.X, y_all, grp_all):
        train_prior_vec[te_idx] = float(y_all[tr_idx].mean())

    p_emp_all = (1.0 - ds_full.dataframe["empirical_pass_rate"].to_numpy(dtype=float))

    print(
        f"Loaded FlakeFlagger: n={len(y_all)}, projects={len(np.unique(grp_all))}, "
        f"flaky={int(y_all.sum())} ({y_all.mean():.4f}), empirical_rate_matched={int(np.isfinite(p_emp_all).sum())}",
        flush=True,
    )

    runs_out: list[dict[str, object]] = []
    # Keep OOF probabilities for paired project-level calibration tests and Track B
    oof_per_proj_map: dict[tuple[str, str, str, str], dict[str, dict[str, float]]] = {}
    best_oof_by_fset: dict[str, tuple[float, str, np.ndarray]] = {}

    for fset in cfg["feature_sets"]:
        ds = load_flakeflagger_dataset(feature_set=fset, include_empirical_rates=True)
        print(f"\n=== TRACK A — FEATURE SET: {fset} ({len(ds.feature_columns)} features) ===", flush=True)
        for spec in cfg["models"]:
            mname = str(spec["model_name"])
            cw = spec.get("class_weight")
            cal = str(spec["calibration"])
            res = run_group_cv_benchmark(
                X=ds.X,
                y=ds.y,
                groups=ds.groups,
                model_name=mname,
                feature_set=fset,
                calibration_method=cal,
                class_weight=cw,
                n_splits=n_splits,
                random_state=seed,
            )
            per_proj = _per_project_metrics(y_all, res.oof_flaky_probs, grp_all, train_prior_vec)
            macro = _macro_project_summary(per_proj)

            fold_pr = float(np.nanmean([float(f["pr_auc"]) for f in res.fold_metrics_at_05]))
            fold_roc = float(np.nanmean([float(f["roc_auc"]) for f in res.fold_metrics_at_05]))
            fold_brier = float(np.nanmean([float(f["brier_score"]) for f in res.fold_metrics_at_05]))
            fold_ll = float(np.nanmean([float(f["log_loss"]) for f in res.fold_metrics_at_05]))
            fold_ece = float(np.nanmean([float(f["ece"]) for f in res.fold_metrics_at_05]))
            fold_aece = float(np.nanmean([float(f["adaptive_ece"]) for f in res.fold_metrics_at_05]))

            oof_per_proj_map[(fset, mname, str(cw), cal)] = per_proj
            # Track lowest fold log-loss non-dummy model per feature set for Track B sequential prior
            if mname != "dummy_prior":
                cur_best = best_oof_by_fset.get(fset)
                if cur_best is None or fold_ll < cur_best[0]:
                    best_oof_by_fset[fset] = (fold_ll, f"{mname}(cw={cw},cal={cal})", res.oof_flaky_probs)

            runs_out.append(
                {
                    "feature_set": fset,
                    "n_features": len(ds.feature_columns),
                    "model_name": mname,
                    "class_weight": cw,
                    "calibration": cal,
                    "fold_means": {
                        "pr_auc": fold_pr,
                        "roc_auc": fold_roc,
                        "brier_score": fold_brier,
                        "log_loss": fold_ll,
                        "ece": fold_ece,
                        "adaptive_ece": fold_aece,
                    },
                    "project_macro": macro,
                    "pooled_at_05": res.pooled_metrics_at_05,
                    "fold_metrics": list(res.fold_metrics_at_05),
                    "per_project": per_proj,
                    "reliability_bins": list(res.reliability_bins),
                }
            )
            print(
                f"  {mname:19s} cw={str(cw):8s} cal={cal:11s} | "
                f"FoldPR={fold_pr:.4f} FoldLL={fold_ll:.4f} FoldBrier={fold_brier:.4f} "
                f"FoldECE={fold_ece:.4f} FoldAECE={fold_aece:.4f} | "
                f"ProjBSS={macro['proj_macro_brier_skill_score']:+.4f}",
                flush=True,
            )

    # Paired project-level (n=24 projects!) calibration tests (Holm-adjusted per metric)
    projects = sorted(np.unique(grp_all).tolist())
    cal_pairs: list[tuple[tuple[str, str, str, str], tuple[str, str, str, str], str]] = []
    for fset in ("static_plus_churn", "full"):
        for mname, cw in (("logistic_regression", "balanced"), ("random_forest", "balanced"), ("hist_gbdt", None)):
            for cal in ("sigmoid", "isotonic", "temperature"):
                cal_pairs.append(
                    ((fset, mname, str(cw), cal), (fset, mname, str(cw), "none"), f"{fset}:{mname}:{cal}_vs_none")
                )

    paired_cal_out: dict[str, dict[str, dict[str, object]]] = {}
    for metric_key in ("brier_score", "log_loss", "adaptive_ece", "pr_auc"):
        raw_ps: list[float | None] = []
        entries: list[tuple[str, dict[str, object]]] = []
        for k_cal, k_raw, lbl in cal_pairs:
            va = [oof_per_proj_map[k_cal][p][metric_key] for p in projects]
            vb = [oof_per_proj_map[k_raw][p][metric_key] for p in projects]
            st = paired_comparison_stats(va, vb, n_boot=n_boot, seed=seed, resample_unit="project")
            raw_ps.append(st["wilcoxon_p"])  # type: ignore[arg-type]
            entries.append((lbl, st))
        paired_cal_out[metric_key] = {}
        for (lbl, st), ap in zip(entries, holm_bonferroni_adjust(raw_ps)):
            st["wilcoxon_p_holm"] = ap
            paired_cal_out[metric_key][lbl] = st

    # Track B: [SIMULATED SEQUENTIAL] Beta-Binomial updater driven by real empirical rates
    seq_results: dict[str, object] = {}
    for fset in ("static_plus_churn", "full"):
        fold_ll, label, best_oof = best_oof_by_fset[fset]
        print(f"\n=== TRACK B [SIMULATED SEQUENTIAL] — Cold-Start Prior: {fset} / {label} (FoldLL={fold_ll:.4f}) ===", flush=True)
        sim_res = _run_sequential_simulation(
            p_emp=p_emp_all,
            is_flaky=y_all,
            ml_prior=best_oof,
            train_base_rate=train_prior_vec,
            horizons=[int(h) for h in cfg["seq_horizons"]],
            kappas=[int(k) for k in cfg["seq_kappas"]],
            seeds=[int(s) for s in cfg["seq_seeds"]],
            ci_level=float(cfg["seq_ci_level"]),
        )
        sim_res["selected_cold_start_model"] = label
        sim_res["selected_cold_start_fold_log_loss"] = float(fold_ll)
        seq_results[fset] = sim_res

        for k_key in ("kappa_20",):
            print(f"  [{k_key}]", flush=True)
            for pname in ("uninformative_uniform", "global_train_base_rate", "cold_start_ml_prior"):
                for row in sim_res["by_kappa"][k_key][pname]:
                    if int(row["n_obs"]) in (0, 10, 50, 100):
                        print(
                            f"    {pname:23s} n={int(row['n_obs']):3d} | "
                            f"Brier={row['brier_vs_emp_q']:.5f} MAE={row['mae_vs_emp_q']:.4f} "
                            f"CI_cov(all/flaky)={row['ci_coverage_all']:.3f}/{row['ci_coverage_flaky']:.3f} "
                            f"Width={row['mean_ci_width']:.3f} FlakyFalseConf={row['flaky_false_confident_q_lo_gt_095']:.3f}",
                            flush=True,
                        )

    out_path = REPO_ROOT / "experiments" / "results" / "exp_q_002_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "dataset": cfg["dataset"],
                "config": cfg,
                "caveats": {
                    "project_clustering": "Paired calibration tests resample at the project unit (n=24 projects, 23 for PR-AUC excluding jimfs with 0 flaky tests).",
                    "snapshot_only_dataset": "FlakeFlagger lacks per-build timestamps and per-run duration variance; Track B is [SIMULATED SEQUENTIAL] over real test_results.csv empirical failure rates.",
                    "prevalence_heterogeneity": "Project flaky prevalence spans 0.0% (jimfs) to 62.0% (alluxio); macro/project metrics avoid pooled OOF distortion.",
                },
                "track_a_runs": runs_out,
                "track_a_paired_project_calibration_holm": paired_cal_out,
                "track_b_simulated_sequential": seq_results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-Q-002 results -> {out_path}")


if __name__ == "__main__":
    main()

