"""Reproducible runner for EXP-R-002: SZZ v2, latency-safe history & 3-protocol eval (`T-017`).

Preserves `experiments/results/exp_r_001_results.json` unchanged as historical preliminary output.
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
from ml.change_risk.features import DIFF_FEATURE_COLUMNS, build_commit_feature_table  # noqa: E402
from ml.change_risk.pipeline import (  # noqa: E402
    bootstrap_pr_auc_delta_ci,
    evaluate_chronological_split,
    evaluate_cross_project_risk,
    evaluate_per_project_chronological,
)


def _run_suite_variant(
    feat_df: pd.DataFrame,
    cfg: dict[str, object],
    variant_name: str,
) -> dict[str, object]:
    feature_map = {
        "diff_only": list(DIFF_FEATURE_COLUMNS),
        "diff_plus_repo_commit_history": list(DIFF_FEATURE_COLUMNS)
        + [
            "repo_prior_max_file_commits",
            "repo_prior_mean_file_commits",
            "repo_prior_author_commits",
        ],
        "diff_plus_full_history_latency_safe": list(DIFF_FEATURE_COLUMNS)
        + [
            "repo_prior_max_file_commits",
            "repo_prior_mean_file_commits",
            "repo_prior_author_commits",
            "prior_buggy_file_commits",
        ],
    }

    y = feat_df["is_buggy_commit"]
    ts = feat_df["committed_ts"]
    groups = feat_df["project"]
    seed = int(cfg["seed"])
    train_frac = float(cfg["train_fraction"])
    n_boot = int(cfg["n_bootstrap"])

    runs: list[dict[str, object]] = []
    churn_pooled_probs: np.ndarray | None = None
    churn_pooled_labels: np.ndarray | None = None
    churn_cp_probs: np.ndarray | None = None
    churn_cp_labels: np.ndarray | None = None

    for fset in cfg["feature_sets"]:
        cols = feature_map[str(fset)]
        X = feat_df[cols]
        for spec in cfg["models"]:
            mname = str(spec["model_name"])
            cal = str(spec["calibration"])
            cw = spec.get("class_weight")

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

            if mname == "churn_heuristic" and churn_pooled_probs is None:
                churn_pooled_probs = pooled.test_probabilities
                churn_pooled_labels = pooled.test_labels
                churn_cp_probs = cp.test_probabilities
                churn_cp_labels = cp.test_labels

            ci_pooled = bootstrap_pr_auc_delta_ci(
                churn_pooled_labels if churn_pooled_labels is not None else pooled.test_labels,
                pooled.test_probabilities,
                churn_pooled_probs if churn_pooled_probs is not None else pooled.test_probabilities,
                n_boot=n_boot,
                seed=seed,
            )
            ci_cp = bootstrap_pr_auc_delta_ci(
                churn_cp_labels if churn_cp_labels is not None else cp.test_labels,
                cp.test_probabilities,
                churn_cp_probs if churn_cp_probs is not None else cp.test_probabilities,
                n_boot=n_boot,
                seed=seed,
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
            valid_pp_rocs = [res.metrics["roc_auc"] for res in pp.values() if not np.isnan(res.metrics["roc_auc"])]

            runs.append(
                {
                    "feature_set": fset,
                    "model_name": mname,
                    "class_weight": cw,
                    "calibration": cal,
                    "pooled_chronological": {
                        "n_train": pooled.n_train,
                        "n_test": pooled.n_test,
                        "metrics": pooled.metrics,
                        "delta_pr_auc_vs_churn_ci": ci_pooled,
                    },
                    "cross_project": {
                        "n_samples": cp.n_test,
                        "metrics": cp.metrics,
                        "delta_pr_auc_vs_churn_ci": ci_cp,
                    },
                    "per_project_chronological": {
                        "macro_mean_pr_auc": float(np.mean(valid_pp_prs)) if valid_pp_prs else float("nan"),
                        "macro_mean_roc_auc": float(np.mean(valid_pp_rocs)) if valid_pp_rocs else float("nan"),
                        "projects": pp_dict,
                    },
                }
            )
            if variant_name == "all_commits":
                print(
                    f"[{fset:35s}] {mname:19s} cal={cal:7s} | "
                    f"PP-PR={runs[-1]['per_project_chronological']['macro_mean_pr_auc']:.4f} "
                    f"PooledPR={pooled.metrics['pr_auc']:.4f} "
                    f"CP-FoldPR={cp.metrics['fold_mean_pr_auc']:.4f} "
                    f"CP-Brier={cp.metrics['fold_mean_brier_score']:.4f} "
                    f"CI_CP=[{ci_cp['ci_low']:+.3f},{ci_cp['ci_high']:+.3f}]",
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
        (REPO_ROOT / "experiments" / "configurations" / "exp_r_002.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    v2_raw = pd.read_parquet(d4j_dir / "traces" / "szz_commits_v2.parquet")

    # Compute latency-safe `prior_buggy_file_commits` strictly using `earliest_fixed_ts < committed_ts`
    tbl = build_commit_feature_table(
        v2_raw,
        include_history=True,
        include_buggy_history=True,
        label_available_ts_col="earliest_fixed_ts",
    )
    # Attach full-repo commit history & bulk flag aligned by (project, sha)
    extra_cols = v2_raw[
        [
            "project",
            "sha",
            "repo_prior_max_file_commits",
            "repo_prior_mean_file_commits",
            "repo_prior_author_commits",
            "is_bulk_commit",
            "earliest_fixed_ts",
        ]
    ]
    feat_df = tbl.merge(extra_cols, on=["project", "sha"], how="left")

    print(
        f"Loaded SZZ v2: {len(feat_df)} non-empty commits "
        f"(buggy={int(feat_df['is_buggy_commit'].sum())}, "
        f"rate={feat_df['is_buggy_commit'].mean():.3f}, "
        f"nonzero prior_buggy_file_commits={int((feat_df['prior_buggy_file_commits'] > 0).sum())})",
        flush=True,
    )

    print("\n=== VARIANT 1: ALL NON-EMPTY COMMITS ===")
    all_res = _run_suite_variant(feat_df, cfg, "all_commits")

    no_bulk_df = feat_df[feat_df["is_bulk_commit"] == 0].reset_index(drop=True)
    print(f"\n=== VARIANT 2: EXCLUDING BULK/REFACTORING COMMITS (n={len(no_bulk_df)}, buggy={int(no_bulk_df['is_buggy_commit'].sum())}) ===")
    no_bulk_res = _run_suite_variant(no_bulk_df, cfg, "no_bulk_commits")
    for r in no_bulk_res["runs"]:
        if r["model_name"] in ("churn_heuristic", "random_forest", "hist_gbdt") and r["calibration"] in ("none", "sigmoid"):
            print(
                f"  [no_bulk {r['feature_set']:35s}] {r['model_name']:16s} cal={r['calibration']:7s} | "
                f"PP-PR={r['per_project_chronological']['macro_mean_pr_auc']:.4f} "
                f"PooledPR={r['pooled_chronological']['metrics']['pr_auc']:.4f} "
                f"CP-FoldPR={r['cross_project']['metrics']['fold_mean_pr_auc']:.4f} "
                f"CP-ROC={r['cross_project']['metrics']['fold_mean_roc_auc']:.4f}",
                flush=True,
            )

    out_path = REPO_ROOT / "experiments" / "results" / "exp_r_002_results.json"
    out_path.write_text(
        json.dumps(
            {
                "experiment_id": cfg["experiment_id"],
                "dataset": cfg["dataset"],
                "config": cfg,
                "nonzero_latency_safe_bug_history_rows": int((feat_df["prior_buggy_file_commits"] > 0).sum()),
                "variants": {
                    "all_commits": all_res,
                    "no_bulk_commits": no_bulk_res,
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nSaved EXP-R-002 results -> {out_path}")


if __name__ == "__main__":
    main()

