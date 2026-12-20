"""Reproducible runner for EXP-R-001: Defects4J SZZ Change-Risk Prediction."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pandas as pd  # noqa: E402

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from ml.change_risk.features import (  # noqa: E402
    DIFF_FEATURE_COLUMNS,
    HISTORY_FEATURE_COLUMNS,
    build_commit_feature_table,
)
from ml.change_risk.pipeline import (  # noqa: E402
    evaluate_chronological_split,
    evaluate_cross_project_risk,
)


def main() -> None:
    cfg = yaml.safe_load(
        (REPO_ROOT / "experiments" / "configurations" / "exp_r_001.yaml").read_text(encoding="utf-8")
    )
    d4j_dir = resolve_defects4j_dir()
    commits_df = pd.read_parquet(d4j_dir / "traces" / "szz_commits.parquet")

    feat_df = build_commit_feature_table(commits_df, include_history=True)
    pos_count = int(feat_df["is_buggy_commit"].sum())
    print(
        f"Loaded {len(feat_df)} SZZ commits across {feat_df['project'].nunique()} projects "
        f"(defect_inducing={pos_count}, clean={len(feat_df) - pos_count}, rate={pos_count / len(feat_df):.3f})",
        flush=True,
    )

    out_dir = REPO_ROOT / "experiments" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "exp_r_001_results.json"

    runs: list[dict[str, object]] = []
    for fset in cfg["feature_sets"]:
        cols = (
            list(DIFF_FEATURE_COLUMNS + HISTORY_FEATURE_COLUMNS)
            if fset == "diff_plus_history"
            else list(DIFF_FEATURE_COLUMNS)
        )
        X = feat_df[cols]
        y = feat_df["is_buggy_commit"]
        ts = feat_df["committed_ts"]
        groups = feat_df["project"]

        for spec in cfg["models"]:
            # 1. Global chronological split across all commits
            chrono_res = evaluate_chronological_split(
                X=X,
                y=y,
                timestamps=ts,
                model_name=spec["model_name"],
                train_fraction=float(cfg["train_fraction"]),
                calibration_method=spec["calibration"],
                class_weight=spec.get("class_weight"),
                random_state=int(cfg["seed"]),
            )
            # 2. Cross-project GroupKFold across the 5 projects
            cp_res = evaluate_cross_project_risk(
                X=X,
                y=y,
                groups=groups,
                model_name=spec["model_name"],
                calibration_method=spec["calibration"],
                class_weight=spec.get("class_weight"),
                n_splits=5,
                random_state=int(cfg["seed"]),
            )
            runs.append(
                {
                    "feature_set": fset,
                    "model_name": spec["model_name"],
                    "class_weight": spec.get("class_weight"),
                    "calibration": spec["calibration"],
                    "chronological": {
                        "n_train": chrono_res.n_train,
                        "n_test": chrono_res.n_test,
                        "metrics": chrono_res.metrics,
                    },
                    "cross_project": {
                        "n_samples": cp_res.n_test,
                        "metrics": cp_res.metrics,
                    },
                }
            )
            cm = chrono_res.metrics
            pm = cp_res.metrics
            print(
                f"[{fset:17s}] {spec['model_name']:19s} cal={spec['calibration']:7s} | "
                f"Chrono PR={cm['pr_auc']:.4f} R@20%={cm['recall_at_20pct']:.3f} Brier={cm['brier_score']:.4f} | "
                f"CrossProj FoldPR={pm['fold_mean_pr_auc']:.4f} FoldROC={pm['fold_mean_roc_auc']:.4f} Brier={pm['fold_mean_brier_score']:.4f}",
                flush=True,
            )

    payload = {
        "experiment_id": cfg["experiment_id"],
        "dataset": cfg["dataset"],
        "n_commits": len(feat_df),
        "n_defect_inducing": pos_count,
        "runs": runs,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved EXP-R-001 results to: {out_path}")


if __name__ == "__main__":
    main()

