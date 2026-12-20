"""Reproducible runner for EXP-Q-001: FlakeFlagger Test-Reliability Baseline."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import yaml

# Allow running directly as `python scripts/run_exp_q_001.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.flakeflagger.loader import load_flakeflagger_dataset  # noqa: E402
from ml.test_reliability.pipeline import run_group_cv_benchmark  # noqa: E402


def main() -> None:
    cfg_path = REPO_ROOT / "experiments" / "configurations" / "exp_q_001.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    out_dir = REPO_ROOT / "experiments" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "exp_q_001_results.json"

    summary_rows: list[dict[str, object]] = []
    for fset in cfg["feature_sets"]:
        dataset = load_flakeflagger_dataset(feature_set=fset, include_empirical_rates=True)
        X, y, groups = dataset.X, dataset.y, dataset.groups

        for spec in cfg["models"]:
            res = run_group_cv_benchmark(
                X=X,
                y=y,
                groups=groups,
                model_name=spec["model_name"],
                feature_set=fset,
                calibration_method=spec["calibration"],
                class_weight=spec.get("class_weight"),
                n_splits=int(cfg["n_splits"]),
                random_state=int(cfg["seed"]),
            )
            summary_rows.append(
                {
                    "feature_set": fset,
                    "model_name": spec["model_name"],
                    "class_weight": spec.get("class_weight"),
                    "calibration": spec["calibration"],
                    "n_samples": res.n_samples,
                    "n_projects": res.n_projects,
                    "pooled_at_05": res.pooled_metrics_at_05,
                    "pooled_at_oof_thr": res.pooled_metrics_at_oof_thr,
                    "fold_metrics": list(res.fold_metrics_at_05),
                    "reliability_bins": list(res.reliability_bins),
                }
            )
            m05 = res.pooled_metrics_at_05
            mt = res.pooled_metrics_at_oof_thr
            print(
                f"[{fset:6s}] {spec['model_name']:19s} cw={str(spec.get('class_weight')):8s} cal={spec['calibration']:8s} "
                f"| PR-AUC={m05['pr_auc']:.4f} ROC={m05['roc_auc']:.4f} "
                f"Brier={m05['brier_score']:.4f} ECE={m05['ece']:.4f} "
                f"F1@0.5={m05['f1']:.4f} F1@OOF={mt['f1']:.4f} (P={mt['precision']:.3f}, R={mt['recall']:.3f})",
                flush=True,
            )

    payload = {
        "experiment_id": cfg["experiment_id"],
        "dataset": cfg["dataset"],
        "cv_strategy": cfg["cv_strategy"],
        "n_splits": cfg["n_splits"],
        "seed": cfg["seed"],
        "runs": summary_rows,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"\nSaved experiment results to: {out_path}")


if __name__ == "__main__":
    main()

