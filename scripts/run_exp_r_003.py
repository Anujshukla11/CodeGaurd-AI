"""Reproducible runner for EXP-R-003 (`T-021`, `RQ5`): pre-commit arch-metric ablation.

Preserves `exp_r_001_results.json` and `exp_r_002_results.json` completely untouched.
All architecture metrics come strictly from `commit.parents[0]` (pre-commit snapshot).
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from ml.change_risk.features import build_commit_feature_table  # noqa: E402
from ml.change_risk.pipeline import (  # noqa: E402
    bootstrap_pr_auc_delta_ci,
    evaluate_chronological_split,
    evaluate_cross_project_risk,
    evaluate_per_project_chronological,
)


def _held_out_fold_breakdown(
    groups: pd.Series,
    y_true: np.ndarray,
    probs_model: np.ndarray,
    probs_churn: np.ndarray,
    probs_f0: np.ndarray | None,
) -> dict[str, dict[str, float]]:
    """Compute exact per-held-out-project PR-AUC aligned with `GroupKFold(n_splits=5)`."""
    grp_arr = groups.to_numpy(dtype=str)
    gkf = GroupKFold(n_splits=5)
    out: dict[str, dict[str, float]] = {}
    for _, te_idx in gkf.split(np.zeros((len(y_true), 1)), y_true, grp_arr):
        projs = np.unique(grp_arr[te_idx])
        pid = str(projs[0])
        yt = y_true[te_idx]
        row = {
            "n_test": float(len(yt)),
            "n_pos": float(yt.sum()),
            "pos_rate": float(yt.mean()),
            "model_pr_auc": float(average_precision_score(yt, probs_model[te_idx])),
            "churn_pr_auc": float(average_precision_score(yt, probs_churn[te_idx])),
        }
        row["delta_vs_churn"] = row["model_pr_auc"] - row["churn_pr_auc"]
        if probs_f0 is not None:
            row["f0_diff_pr_auc"] = float(average_precision_score(yt, probs_f0[te_idx]))
            row["delta_vs_f0"] = row["model_pr_auc"] - row["f0_diff_pr_auc"]
        out[pid] = row
    return out


def _run_variant(
    feat_df: pd.DataFrame,
    cfg: dict[str, object],
    variant_name: str,
) -> dict[str, object]:
    y = feat_df["is_buggy_commit"]
    ts = feat_df["committed_ts"]
    groups = feat_df["project"]
    seed = int(cfg["seed"])
    train_frac = float(cfg["train_fraction"])
    n_boot = int(cfg["n_bootstrap"])

    runs: list[dict[str, object]] = []
    churn_pooled_p: np.ndarray | None = None
    churn_cp_p: np.ndarray | None = None
    # Track F0_diff_only probabilities per (model_name, calibration, class_weight) for paired delta vs F0
    f0_pooled_map: dict[tuple[str, str, str], np.ndarray] = {}
    f0_cp_map: dict[tuple[str, str, str], np.ndarray] = {}

    for fset_name, cols in cfg["feature_sets"].items():
        X = feat_df[list(cols)]
        for spec in cfg["models"]:
            mname = str(spec["model_name"])
            cal = str(spec["calibration"])
            cw = spec.get("class_weight")
            if mname == "churn_heuristic" and "total_churn" not in cols:
                continue
            model_key = (mname, cal, str(cw))

            pooled = evaluate_chronological_split(
                X=X, y=y, timestamps=ts, model_name=mname,
                train_fraction=train_frac, calibration_method=cal,
                class_weight=cw, random_state=seed,
            )
            cp = evaluate_cross_project_risk(
                X=X, y=y, groups=groups, model_name=mname,
                calibration_method=cal, class_weight=cw,
                n_splits=5, random_state=seed,
            )
            pp = evaluate_per_project_chronological(
                X=X, y=y, timestamps=ts, groups=groups, model_name=mname,
                train_fraction=train_frac, calibration_method=cal,
                class_weight=cw, random_state=seed,
            )

            if mname == "churn_heuristic" and churn_pooled_p is None:
                churn_pooled_p = pooled.test_probabilities
                churn_cp_p = cp.test_probabilities

            if fset_name == "F0_diff_only":
                f0_pooled_map[model_key] = pooled.test_probabilities
                f0_cp_map[model_key] = cp.test_probabilities

            ci_pooled_churn = bootstrap_pr_auc_delta_ci(
                pooled.test_labels, pooled.test_probabilities, churn_pooled_p, n_boot=n_boot, seed=seed
            )
            ci_cp_churn = bootstrap_pr_auc_delta_ci(
                cp.test_labels, cp.test_probabilities, churn_cp_p, n_boot=n_boot, seed=seed
            )

            f0_pooled = f0_pooled_map.get(model_key)
            f0_cp = f0_cp_map.get(model_key)
            ci_pooled_f0 = (
                bootstrap_pr_auc_delta_ci(pooled.test_labels, pooled.test_probabilities, f0_pooled, n_boot=n_boot, seed=seed)
                if f0_pooled is not None and fset_name != "F0_diff_only"
                else None
            )
            ci_cp_f0 = (
                bootstrap_pr_auc_delta_ci(cp.test_labels, cp.test_probabilities, f0_cp, n_boot=n_boot, seed=seed)
                if f0_cp is not None and fset_name != "F0_diff_only"
                else None
            )

            fold_breakdown = _held_out_fold_breakdown(
                groups, cp.test_labels, cp.test_probabilities, churn_cp_p, f0_cp
            )
            pp_dict = {
                pid: {
                    "n_train": res.n_train,
                    "n_test": res.n_test,
                    "metrics": res.metrics,
                }
                for pid, res in pp.items()
            }
            valid_pp_prs = [res.metrics["pr_auc"] for res in pp.values() if not np.isnan(res.metrics["pr_auc"])]

            runs.append(
                {
                    "feature_set": fset_name,
                    "n_features": len(cols),
                    "model_name": mname,
                    "class_weight": cw,
                    "calibration": cal,
                    "pooled_chronological": {
                        "n_train": pooled.n_train,
                        "n_test": pooled.n_test,
                        "n_test_pos": int(pooled.test_labels.sum()),
                        "pos_rate": float(pooled.test_labels.mean()),
                        "metrics": pooled.metrics,
                        "delta_pr_auc_vs_churn_ci": ci_pooled_churn,
                        "delta_pr_auc_vs_f0_ci": ci_pooled_f0,
                    },
                    "cross_project": {
                        "n_samples": cp.n_test,
                        "pos_rate": float(cp.test_labels.mean()),
                        "metrics": cp.metrics,
                        "delta_pr_auc_vs_churn_ci": ci_cp_churn,
                        "delta_pr_auc_vs_f0_ci": ci_cp_f0,
                        "held_out_folds": fold_breakdown,
                    },
                    "per_project_chronological": {
                        "macro_mean_pr_auc": float(np.mean(valid_pp_prs)) if valid_pp_prs else float("nan"),
                        "projects": pp_dict,
                    },
                }
            )
            if mname in ("churn_heuristic", "random_forest", "hist_gbdt") and (
                cal == "sigmoid" or mname == "churn_heuristic"
            ):
                f0_str = ""
                if ci_cp_f0 is not None:
                    f0_str = f" ΔF0_CP={ci_cp_f0['delta']:+.4f}[{ci_cp_f0['ci_low']:+.3f},{ci_cp_f0['ci_high']:+.3f}]"
                print(
                    f"  [{variant_name:7s}] {fset_name:40s} {mname:15s} | "
                    f"PooledPR={pooled.metrics['pr_auc']:.4f} CP-FoldPR={cp.metrics['fold_mean_pr_auc']:.4f} "
                    f"CP-Brier={cp.metrics['fold_mean_brier_score']:.4f}{f0_str}",
                    flush=True,
                )

    return {
        "variant": variant_name,
        "n_commits": int(len(feat_df)),
        "n_buggy": int(feat_df["is_buggy_commit"].sum()),
        "positive_rate": float(feat_df["is_buggy_commit"].mean()),
        "runs": runs,
    }


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_r_003.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    szz_v2 = pd.read_parquet(d4j_dir / "traces" / "szz_commits_v2.parquet")
    arch_df = pd.read_parquet(d4j_dir / "traces" / "szz_v2_arch_features.parquet")

    # Build latency-safe history table matching EXP-R-002 identically
    tbl = build_commit_feature_table(
        szz_v2,
        include_history=True,
        include_buggy_history=True,
        label_available_ts_col="earliest_fixed_ts",
    )
    extra_cols = szz_v2[
        [
            "project",
            "sha",
            "repo_prior_max_file_commits",
            "repo_prior_mean_file_commits",
            "repo_prior_author_commits",
            "is_bulk_commit",
        ]
    ]
    feat_df = tbl.merge(extra_cols, on=["project", "sha"], how="left").merge(
        arch_df, on=["project", "sha"], how="left"
    )
    assert len(feat_df) == len(szz_v2), "Merge cardinality mismatch!"

    # Correlational diagnostic ONLY (never causal!)
    arch_cols = list(cfg["feature_sets"]["A0_arch_only"])
    corr_diag: dict[str, dict[str, float]] = {}
    for col in ["total_churn", "num_files_changed", *arch_cols]:
        sel_cols = list(dict.fromkeys([col, "is_buggy_commit", "total_churn"]))
        sub = feat_df[sel_cols].dropna(subset=[col])
        if len(sub) < 5 or sub[col].nunique() < 2:
            continue
        rho_y, p_y = spearmanr(sub[col], sub["is_buggy_commit"])
        rho_c, _ = spearmanr(sub[col], sub["total_churn"])
        corr_diag[col] = {
            "n_non_null": int(len(sub)),
            "spearman_with_is_buggy": round(float(rho_y), 4),
            "spearman_p_value": float(p_y),
            "spearman_with_total_churn": round(float(rho_c), 4),
        }

    print(
        f"Loaded EXP-R-003 dataset: {len(feat_df)} commits, "
        f"buggy={int(feat_df['is_buggy_commit'].sum())} ({feat_df['is_buggy_commit'].mean():.3f}), "
        f"matched_parent_prod={int((feat_df['arch_matched_prod_classes']>0).sum())}, "
        f"parent_ts_le_commit={int(feat_df['parent_ts_le_commit'].sum())}/{len(feat_df)}",
        flush=True,
    )

    print("\n=== CORRELATIONAL SPEARMAN DIAGNOSTICS (NOT CAUSAL) ===")
    for col, st in corr_diag.items():
        print(
            f"  {col:32s} n={st['n_non_null']:4d} | rho(buggy)={st['spearman_with_is_buggy']:+.4f} "
            f"(p={st['spearman_p_value']:.4g}) | rho(churn)={st['spearman_with_total_churn']:+.4f}",
            flush=True,
        )

    print("\n=== VARIANT 1: ALL NON-EMPTY COMMITS ===")
    all_res = _run_variant(feat_df, cfg, "all_commits")

    no_bulk = feat_df[feat_df["is_bulk_commit"] == 0].reset_index(drop=True)
    print(f"\n=== VARIANT 2: NO_BULK SENSITIVITY (n={len(no_bulk)}, buggy={int(no_bulk['is_buggy_commit'].sum())}) ===")
    no_bulk_res = _run_variant(no_bulk, cfg, "no_bulk")

    out_path = REPO_ROOT / "experiments" / "results" / "exp_r_003_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "dataset": cfg["dataset"],
                "config": cfg,
                "coverage_stats": {
                    "n_commits": int(len(feat_df)),
                    "n_matched_parent_prod": int((feat_df["arch_matched_prod_classes"] > 0).sum()),
                    "parent_ts_le_commit_count": int(feat_df["parent_ts_le_commit"].sum()),
                    "nonzero_latency_safe_bug_history": int((feat_df["prior_buggy_file_commits"] > 0).sum()),
                },
                "caveats": {
                    "correlation_not_causation": "Spearman correlations diagnose associations and churn collinearity only — NOT causal defect drivers.",
                    "sampled_prevalence": "17.6% SZZ-sampled positive prevalence exceeds natural repo rates (~0.9%–1.8%); interpret PR-AUC in context.",
                    "residual_szz_confound": "Residual 19.2x median churn confound (ISS-001) persists in szz_commits_v2.",
                    "commit_bootstrap_unit": "Commit-level bootstrap CI does NOT capture all cross-repository variability across 5 repos.",
                },
                "correlational_diagnostics_not_causal": corr_diag,
                "variants": {
                    "all_commits": all_res,
                    "no_bulk_commits": no_bulk_res,
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-R-003 results -> {out_path}")


if __name__ == "__main__":
    main()

