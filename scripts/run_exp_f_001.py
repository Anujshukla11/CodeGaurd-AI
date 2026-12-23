"""CLI runner for EXP-F-001 (`T-023`) — gated, cached, atomic & checkpoint-resumable.

NOT executed until explicit run approval (`--approved-full-run`).
Writes strictly to `experiments/results/exp_f_001_results.json` (unless `--output` is set).
Refuses to overwrite existing output files without explicit `--overwrite`.
Preserves ALL existing EXP-P, EXP-Q, and EXP-R artifacts untouched.

Restart/recovery semantics:
- Every checkpoint file and the final output are written atomically (same-directory temp file
  + `flush` + `os.fsync` + `os.replace`). On write failure, prior valid checkpoints remain intact.
- Recoverable unit: completed scenarios (`scenario_<name>.json`) and completed sensitivity
  sweeps (`sensitivity_sweeps.json`). Each carries `status: "complete"`, `seeds`, `budget_keys`,
  `completed_utc`, `schema_version`, and `fingerprint_sha256`.
- Non-recoverable mid-unit: an interrupted in-progress scenario restarts cleanly from scratch
  upon `--resume` so partial scenario/budget/seed work can never be mistaken for complete results.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Mapping, Sequence

import numpy as np
import pandas as pd
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.evaluation.exp_f_001_harness import (  # noqa: E402
    BugScenarioData,
    EvalCache,
    SCENARIO_FAMILIES,
    adjust_family_p_values,
    compute_triage_macro_metrics,
    evaluate_episode_policy,
    paired_policy_summary,
    simulate_bug_episode,
    tune_lopo_policy_thresholds,
)
from benchmark.flakeflagger.loader import load_flakeflagger_dataset, resolve_flakeflagger_dir  # noqa: E402
from ml.failure_analysis.triage import PolicyConfig  # noqa: E402
from ml.test_ranking.two_stage import CandidateArchRecord  # noqa: E402

CHECKPOINT_SCHEMA_VERSION = "exp_f_001_ckpt_v1"

METRIC_KEYS = (
    "fault_detection_rate",
    "ttfd_seconds",
    "ttfd_found",
    "ttfd_surfaced_seconds",
    "ttfd_surfaced_found",
    "wasted_flaky_alerts",
    "false_suppression_rate",
    "missed_regression",
    "num_reruns",
    "own_rerun_cost_seconds",
    "canary_cost_seconds",
    "rerun_cost_seconds",
    "rerun_cost_frac",
    "total_cost_frac",
)
PAIRED_METRIC_FAMILIES = (
    "wasted_flaky_alerts",
    "false_suppression_rate",
    "missed_regression",
    "ttfd_seconds",
    "rerun_cost_frac",
)
CAPPED_POLICIES = (
    "P0_ordinary_no_reliability",
    "P1_punitive_iq_no_rerun",
    "P2_nonpunitive_flag_no_rerun",
    "P3_rerun_all_k1_capped",
    "P3_rerun_all_k2_capped",
    "P4_selective_rerun_calibrated",
    "P5_combined_twostage_nonpunitive",
)


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical_sha256(obj: Any) -> str:
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    """Write JSON atomically via same-directory temporary file + fsync + `os.replace`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            json.dump(payload, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(str(tmp_path), str(path))
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return "unknown"


def _load_bugs() -> tuple[list[BugScenarioData], Path]:
    d4j_dir = resolve_defects4j_dir()
    p_path = d4j_dir / "traces" / "prioritization_candidates_v3.parquet"
    df = pd.read_parquet(p_path)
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
    return bugs, p_path


def _aggregate_cov_counts(cov_count_dicts: Sequence[Mapping[str, tuple[float, int]]]) -> dict[str, dict[str, float | int]]:
    totals: dict[str, list[float]] = {}
    for d in cov_count_dicts:
        for tier, (hits, n) in d.items():
            cur = totals.setdefault(tier, [0.0, 0.0])
            cur[0] += float(hits)
            cur[1] += float(n)
    return {
        tier: {"hits": int(round(h)), "n": int(round(n)), "coverage": float(h / n) if n > 0 else float("nan")}
        for tier, (h, n) in sorted(totals.items())
    }


def _policy_cfg_for(
    pname: str,
    p_thr: float,
    u_thr: float,
    fixed: Mapping[str, Any],
    k_override: int | None = None,
    uncapped: bool = False,
) -> PolicyConfig:
    k_val = int(k_override) if k_override is not None else (2 if "k2" in pname else int(fixed["k_max_reruns"]))
    return PolicyConfig(
        policy_name=pname,
        rerun_p_flaky_threshold=p_thr,
        rerun_uncertainty_threshold=u_thr,
        flaky_flag_threshold=float(fixed["flaky_flag_threshold"]),
        k_max_reruns=k_val,
        canary_min_observed_exec=int(fixed["canary_min_observed_exec"]),
        canary_min_observed_fails=int(fixed["canary_min_observed_fails"]),
        canary_fail_rate_trigger=float(fixed["canary_fail_rate_trigger"]),
        canary_min_probes=int(fixed["canary_min_probes"]),
        use_canary_probe=pname.startswith(("P4_", "P5_")),
        uncapped_reruns=uncapped,
    )


def _build_compat_fingerprint(
    cfg: Mapping[str, Any],
    dataset_metadata: Mapping[str, Any],
    bugs: Sequence[BugScenarioData],
    git_sha: str,
) -> dict[str, Any]:
    projects = sorted({b.project for b in bugs})
    project_bug_counts = {pid: sum(1 for b in bugs if b.project == pid) for pid in projects}
    fp_body = {
        "schema_version": CHECKPOINT_SCHEMA_VERSION,
        "config_sha256": _canonical_sha256(dict(cfg)),
        "dataset_metadata_sha256": _canonical_sha256(dict(dataset_metadata)),
        "git_sha": git_sha,
        "n_bugs": len(bugs),
        "projects": projects,
        "project_bug_counts": project_bug_counts,
        "capped_policies": list(CAPPED_POLICIES),
        "metric_keys": list(METRIC_KEYS),
    }
    fp_body["fingerprint_sha256"] = _canonical_sha256(fp_body)
    return fp_body


def _validate_manifest_compat(existing: Mapping[str, Any], expected: Mapping[str, Any]) -> None:
    keys_to_check = (
        "schema_version",
        "config_sha256",
        "dataset_metadata_sha256",
        "git_sha",
        "n_bugs",
        "projects",
        "project_bug_counts",
        "capped_policies",
        "metric_keys",
        "fingerprint_sha256",
    )
    mismatches = [k for k in keys_to_check if existing.get(k) != expected.get(k)]
    if mismatches:
        raise ValueError(
            f"Incompatible checkpoint manifest (mismatched fields: {mismatches}). "
            "Refusing to resume stale or mismatched checkpoints."
        )


def _scenario_checkpoint_path(ckpt_dir: Path, scenario_name: str) -> Path:
    safe_name = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in scenario_name)
    return ckpt_dir / f"scenario_{safe_name}.json"


def _run_one_scenario(
    sc: str,
    cfg: Mapping[str, Any],
    bugs: Sequence[BugScenarioData],
    emp_rates: np.ndarray,
    projects: Sequence[str],
    eval_use_cache: bool,
) -> dict[str, Any]:
    fixed = cfg["fixed_parameters"]
    grids = cfg["lopo_tuned_grids"]
    seeds = [int(s) for s in cfg["seeds"]]
    primary_budgets = [float(x) for x in cfg["primary_budgets"]]
    rerun_budget_caps = [float(x) for x in cfg["rerun_budget_caps"]]
    ci_level = float(cfg["ci_level"])
    tuning_budget = cfg["lopo_tuning_budget"]
    tune_pb = float(tuning_budget["primary_budget"])
    tune_rb = float(tuning_budget["rerun_budget_cap"])
    loss_weights = cfg.get("lopo_loss_weights")
    p5_separate = bool(cfg.get("p5_separate_lopo_tuning", True))
    p5_two_stage_cfg = cfg.get("p5_two_stage_config")
    intermittent_prob = float(fixed["intermittent_regression_prob"])
    uncapped_refs = list(cfg.get("uncapped_p3_references", []))
    n_boot = int(cfg["n_bootstrap"])
    n_prior_builds = int(cfg["n_prior_builds"])

    # Fresh per-scenario cache prevents unbounded memory growth across scenarios
    sc_cache = EvalCache() if eval_use_cache else None

    ep_map = {
        (b.project, b.bug_id): [
            simulate_bug_episode(
                b,
                sc,
                emp_rates,
                seed=s + b.bug_id * 100,
                n_prior_builds=n_prior_builds,
                intermittent_regression_prob=intermittent_prob,
            )
            for s in seeds
        ]
        for b in bugs
    }

    lopo_p4 = {
        hp: tune_lopo_policy_thresholds(
            train_bugs=[b for b in bugs if b.project != hp],
            train_episodes_by_bug=ep_map,
            p_flaky_grid=grids["rerun_p_flaky_threshold"],
            uncertainty_grid=grids["rerun_uncertainty_threshold"],
            primary_budget_frac=tune_pb,
            rerun_budget_frac=tune_rb,
            prior_strength_kappa=float(fixed["prior_strength_kappa"]),
            recency_decay=float(fixed["recency_decay"]),
            global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
            held_out_project=hp,
            policy_name="P4_selective_rerun_calibrated",
            ci_level=ci_level,
            flaky_flag_threshold=float(fixed["flaky_flag_threshold"]),
            k_max_reruns=int(fixed["k_max_reruns"]),
            canary_min_observed_exec=int(fixed["canary_min_observed_exec"]),
            canary_min_observed_fails=int(fixed["canary_min_observed_fails"]),
            canary_fail_rate_trigger=float(fixed["canary_fail_rate_trigger"]),
            canary_min_probes=int(fixed["canary_min_probes"]),
            loss_weights=loss_weights,
            seed=seeds[0],
            eval_cache=sc_cache,
        )
        for hp in projects
    }

    if p5_separate:
        lopo_p5 = {
            hp: tune_lopo_policy_thresholds(
                train_bugs=[b for b in bugs if b.project != hp],
                train_episodes_by_bug=ep_map,
                p_flaky_grid=grids["rerun_p_flaky_threshold"],
                uncertainty_grid=grids["rerun_uncertainty_threshold"],
                primary_budget_frac=tune_pb,
                rerun_budget_frac=tune_rb,
                prior_strength_kappa=float(fixed["prior_strength_kappa"]),
                recency_decay=float(fixed["recency_decay"]),
                global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                held_out_project=hp,
                policy_name="P5_combined_twostage_nonpunitive",
                ci_level=ci_level,
                flaky_flag_threshold=float(fixed["flaky_flag_threshold"]),
                k_max_reruns=int(fixed["k_max_reruns"]),
                canary_min_observed_exec=int(fixed["canary_min_observed_exec"]),
                canary_min_observed_fails=int(fixed["canary_min_observed_fails"]),
                canary_fail_rate_trigger=float(fixed["canary_fail_rate_trigger"]),
                canary_min_probes=int(fixed["canary_min_probes"]),
                loss_weights=loss_weights,
                p5_two_stage_config=p5_two_stage_cfg,
                seed=seeds[0],
                eval_cache=sc_cache,
            )
            for hp in projects
        }
    else:
        lopo_p5 = dict(lopo_p4)

    sc_res: dict[str, Any] = {
        "lopo_thresholds_p4_by_project": {k: list(v) for k, v in lopo_p4.items()},
        "lopo_thresholds_p5_by_project": {k: list(v) for k, v in lopo_p5.items()},
        "budgets": {},
        "uncapped_references": {},
    }

    for pb in primary_budgets:
        for rb in rerun_budget_caps:
            bkey = f"primary_{int(round(pb*100))}_rerun_{int(round(rb*100))}"
            per_bug_seed_means: dict[str, list[dict[str, float]]] = {p: [] for p in CAPPED_POLICIES}
            per_seed_vals: dict[str, dict[str, dict[int, list[float]]]] = {
                p: {mk: {s: [] for s in seeds} for mk in METRIC_KEYS} for p in CAPPED_POLICIES
            }
            triage_pairs_all: dict[str, list[tuple[str, str, float]]] = {p: [] for p in CAPPED_POLICIES}
            triage_pairs_by_proj: dict[str, dict[str, list[tuple[str, str, float]]]] = {
                p: {pid: [] for pid in projects} for p in CAPPED_POLICIES
            }
            cov_counts_all: dict[str, list[Mapping[str, tuple[float, int]]]] = {p: [] for p in CAPPED_POLICIES}
            cov_counts_by_proj: dict[str, dict[str, list[Mapping[str, tuple[float, int]]]]] = {
                p: {pid: [] for pid in projects} for p in CAPPED_POLICIES
            }

            for b in bugs:
                p4_thr, u4_thr = lopo_p4[b.project]
                p5_thr, u5_thr = lopo_p5[b.project]
                for p in CAPPED_POLICIES:
                    p_thr, u_thr = (p5_thr, u5_thr) if p.startswith("P5_") else (p4_thr, u4_thr)
                    pcfg = _policy_cfg_for(p, p_thr, u_thr, fixed)
                    seed_ms = []
                    for s, ep in zip(seeds, ep_map[(b.project, b.bug_id)]):
                        m = evaluate_episode_policy(
                            b, ep, pcfg, pb, rb,
                            prior_strength_kappa=float(fixed["prior_strength_kappa"]),
                            recency_decay=float(fixed["recency_decay"]),
                            global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                            ci_level=ci_level,
                            seed=s,
                            p5_two_stage_config=p5_two_stage_cfg,
                            eval_cache=sc_cache,
                        )
                        seed_ms.append(m)
                        for mk in METRIC_KEYS:
                            per_seed_vals[p][mk][s].append(float(m[mk]))
                        pairs = m["triage_pairs"]  # type: ignore[assignment]
                        triage_pairs_all[p].extend(pairs)
                        triage_pairs_by_proj[p][b.project].extend(pairs)
                        cc = m["q_latent_cov_counts"]  # type: ignore[assignment]
                        cov_counts_all[p].append(cc)
                        cov_counts_by_proj[p][b.project].append(cc)
                    per_bug_seed_means[p].append({mk: float(np.mean([sm[mk] for sm in seed_ms])) for mk in METRIC_KEYS})

            pol_out: dict[str, object] = {}
            for p in CAPPED_POLICIES:
                items = per_bug_seed_means[p]
                by_proj = {
                    pid: {
                        mk: float(np.mean([items[i][mk] for i, b in enumerate(bugs) if b.project == pid]))
                        for mk in METRIC_KEYS
                    }
                    for pid in projects
                }
                lang_idx = [i for i, b in enumerate(bugs) if b.project == "Lang"]
                non_lang_idx = [i for i, b in enumerate(bugs) if b.project != "Lang"]
                seed_iqrs = {}
                for mk in METRIC_KEYS:
                    s_means = [float(np.mean(per_seed_vals[p][mk][s])) for s in seeds]
                    seed_iqrs[mk] = [
                        float(np.quantile(s_means, 0.25)),
                        float(np.median(s_means)),
                        float(np.quantile(s_means, 0.75)),
                    ]
                pol_out[p] = {
                    "pooled_bug_mean": {mk: float(np.mean([it[mk] for it in items])) for mk in METRIC_KEYS},
                    "macro_5_projects": {mk: float(np.mean([by_proj[pid][mk] for pid in projects])) for mk in METRIC_KEYS},
                    "lang_only": (
                        {mk: float(np.mean([items[i][mk] for i in lang_idx])) for mk in METRIC_KEYS}
                        if lang_idx else {}
                    ),
                    "non_lang": (
                        {mk: float(np.mean([items[i][mk] for i in non_lang_idx])) for mk in METRIC_KEYS}
                        if non_lang_idx else {}
                    ),
                    "per_project": by_proj,
                    "seed_distribution_iqr": seed_iqrs,
                    "q_latent_cov_by_tier": _aggregate_cov_counts(cov_counts_all[p]),
                    "q_latent_cov_by_tier_per_project": {
                        pid: _aggregate_cov_counts(cov_counts_by_proj[p][pid]) for pid in projects
                    },
                    "triage_quality": compute_triage_macro_metrics(triage_pairs_all[p]),
                    "triage_quality_per_project": {
                        pid: compute_triage_macro_metrics(triage_pairs_by_proj[p][pid]) for pid in projects
                    },
                }

            paired_holm_by_metric: dict[str, dict[str, object]] = {}
            refs = [p for p in CAPPED_POLICIES if p != "P4_selective_rerun_calibrated"]
            for mk in PAIRED_METRIC_FAMILIES:
                family: dict[str, Any] = {}
                raw_ps: list[float | None] = []
                for rname in refs:
                    st = paired_policy_summary(
                        [it[mk] for it in per_bug_seed_means["P4_selective_rerun_calibrated"]],
                        [it[mk] for it in per_bug_seed_means[rname]],
                        n_boot=n_boot,
                        seed=seeds[0],
                    )
                    family[f"P4_vs_{rname}"] = st
                    raw_ps.append(st["wilcoxon_p"])  # type: ignore[arg-type]
                for rname, ap in zip(refs, adjust_family_p_values(raw_ps)):
                    family[f"P4_vs_{rname}"]["wilcoxon_p_holm"] = ap
                paired_holm_by_metric[mk] = family

            sc_res["budgets"][bkey] = {
                "policies": pol_out,
                "paired_p4_holm_by_metric": paired_holm_by_metric,
            }

    for pb in primary_budgets:
        pb_key = f"primary_{int(round(pb*100))}"
        ref_out: dict[str, object] = {}
        for uref in uncapped_refs:
            rname = str(uref["name"])
            k_val = int(uref["k_max_reruns"])
            pcfg = _policy_cfg_for(rname, 0.0, 0.0, fixed, k_override=k_val, uncapped=True)
            items = []
            pairs_all: list[tuple[str, str, float]] = []
            for b in bugs:
                seed_ms = []
                for s, ep in zip(seeds, ep_map[(b.project, b.bug_id)]):
                    m = evaluate_episode_policy(
                        b, ep, pcfg, pb, 0.0,
                        prior_strength_kappa=float(fixed["prior_strength_kappa"]),
                        recency_decay=float(fixed["recency_decay"]),
                        global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                        ci_level=ci_level,
                        seed=s,
                        eval_cache=sc_cache,
                    )
                    seed_ms.append(m)
                    pairs_all.extend(m["triage_pairs"])  # type: ignore[arg-type]
                items.append({mk: float(np.mean([sm[mk] for sm in seed_ms])) for mk in METRIC_KEYS})
            ref_out[rname] = {
                "uncapped_reference": True,
                "k_max_reruns": k_val,
                "pooled_bug_mean": {mk: float(np.mean([it[mk] for it in items])) for mk in METRIC_KEYS},
                "per_project": {
                    pid: {mk: float(np.mean([items[i][mk] for i, b in enumerate(bugs) if b.project == pid])) for mk in METRIC_KEYS}
                    for pid in projects
                },
                "triage_quality": compute_triage_macro_metrics(pairs_all),
            }
        sc_res["uncapped_references"][pb_key] = ref_out

    return sc_res


def _run_sensitivity_sweeps(
    cfg: Mapping[str, Any],
    bugs: Sequence[BugScenarioData],
    emp_rates: np.ndarray,
    out_scenarios: Mapping[str, Any],
    eval_use_cache: bool,
) -> dict[str, Any]:
    fixed = cfg["fixed_parameters"]
    seeds = [int(s) for s in cfg["seeds"]]
    ci_level = float(cfg["ci_level"])
    intermittent_prob = float(fixed["intermittent_regression_prob"])
    n_prior_builds = int(cfg["n_prior_builds"])

    sweep_cfg = cfg.get("sensitivity_sweeps", {})
    sweeps_out: dict[str, Any] = {
        "executed": False,
        "reason_if_skipped": None,
        "notes": (
            "Holds LOPO thresholds tuned at fixed reference config (kappa=5.0, decay=1.0) "
            "while sweeping estimator (prior_strength_kappa, recency_decay) on target scenarios."
        ),
        "results": {},
    }
    if not sweep_cfg.get("enabled", False):
        sweeps_out["reason_if_skipped"] = "disabled_in_yaml"
        return sweeps_out

    sweeps_out["executed"] = True
    sw_pb = float(sweep_cfg["budget"]["primary_budget"])
    sw_rb = float(sweep_cfg["budget"]["rerun_budget_cap"])
    kappas = [float(k) for k in sweep_cfg["prior_strength_kappa"]]
    decays = [float(d) for d in sweep_cfg["recency_decay"]]
    for sc in sweep_cfg["scenarios"]:
        if sc not in out_scenarios:
            raise ValueError(f"Sensitivity sweep scenario '{sc}' must be present in cfg['scenarios']")
        sw_cache = EvalCache() if eval_use_cache else None
        ep_map_sw = {
            (b.project, b.bug_id): [
                simulate_bug_episode(
                    b, sc, emp_rates, seed=s + b.bug_id * 100,
                    n_prior_builds=n_prior_builds, intermittent_regression_prob=intermittent_prob,
                )
                for s in seeds
            ]
            for b in bugs
        }
        sc_sw: dict[str, object] = {}
        lopo_p4_sw = out_scenarios[sc]["lopo_thresholds_p4_by_project"]
        for kappa in kappas:
            for decay in decays:
                skey = f"kappa_{kappa}_decay_{decay}"
                items = []
                covs = []
                for b in bugs:
                    p_thr, u_thr = lopo_p4_sw[b.project]
                    pcfg = _policy_cfg_for("P4_selective_rerun_calibrated", p_thr, u_thr, fixed)
                    seed_ms = []
                    for s, ep in zip(seeds, ep_map_sw[(b.project, b.bug_id)]):
                        m = evaluate_episode_policy(
                            b, ep, pcfg, sw_pb, sw_rb,
                            prior_strength_kappa=kappa,
                            recency_decay=decay,
                            global_prior_flaky_rate=float(fixed["global_prior_flaky_rate"]),
                            ci_level=ci_level,
                            seed=s,
                            eval_cache=sw_cache,
                        )
                        seed_ms.append(m)
                        covs.append(m["q_latent_cov_counts"])  # type: ignore[arg-type]
                    items.append({mk: float(np.mean([sm[mk] for sm in seed_ms])) for mk in METRIC_KEYS})
                sc_sw[skey] = {
                    "prior_strength_kappa": kappa,
                    "recency_decay": decay,
                    "pooled_bug_mean": {mk: float(np.mean([it[mk] for it in items])) for mk in METRIC_KEYS},
                    "q_latent_cov_by_tier": _aggregate_cov_counts(covs),
                }
        sweeps_out["results"][sc] = sc_sw
    return sweeps_out


def run_experiment(
    cfg: Mapping[str, Any],
    bugs: Sequence[BugScenarioData],
    emp_rates: np.ndarray,
    dataset_metadata: Mapping[str, Any],
    *,
    checkpoint_dir: Path | None = None,
    resume: bool = False,
    eval_use_cache: bool = True,
    git_sha_override: str | None = None,
) -> dict[str, Any]:
    """Execute EXP-F-001 purely from `cfg`, optionally checkpointing & resuming per scenario."""
    projects = sorted({b.project for b in bugs})
    project_bug_counts = {pid: sum(1 for b in bugs if b.project == pid) for pid in projects}
    seeds = [int(s) for s in cfg["seeds"]]
    primary_budgets = [float(x) for x in cfg["primary_budgets"]]
    rerun_budget_caps = [float(x) for x in cfg["rerun_budget_caps"]]
    budget_keys = [
        f"primary_{int(round(pb*100))}_rerun_{int(round(rb*100))}"
        for pb in primary_budgets
        for rb in rerun_budget_caps
    ]
    git_sha = git_sha_override if git_sha_override is not None else _git_sha()
    compat_fp = _build_compat_fingerprint(cfg, dataset_metadata, bugs, git_sha)
    fp_hash = str(compat_fp["fingerprint_sha256"])

    manifest: dict[str, Any] | None = None
    manifest_path: Path | None = None
    if checkpoint_dir is not None:
        manifest_path = checkpoint_dir / "manifest.json"
        if resume:
            if not manifest_path.is_file():
                raise FileNotFoundError(f"Cannot resume: missing checkpoint manifest at {manifest_path}")
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            _validate_manifest_compat(manifest, compat_fp)
        else:
            if manifest_path.exists():
                raise FileExistsError(
                    f"Checkpoint manifest already exists at {manifest_path}. "
                    "Pass --resume to continue or specify a new --checkpoint-dir."
                )
            checkpoint_dir.mkdir(parents=True, exist_ok=True)
            manifest = dict(compat_fp)
            manifest["completed_scenarios"] = []
            manifest["sensitivity_sweeps_completed"] = False
            manifest["created_utc"] = datetime.now(timezone.utc).isoformat()
            _atomic_write_json(manifest_path, manifest)
    elif resume:
        raise ValueError("`resume=True` requires `checkpoint_dir`.")

    out_scenarios: dict[str, Any] = {}
    for sc in cfg["scenarios"]:
        if checkpoint_dir is not None and manifest is not None and resume:
            ckpt_path = _scenario_checkpoint_path(checkpoint_dir, sc)
            if sc in manifest.get("completed_scenarios", []) and ckpt_path.is_file():
                ckpt = json.loads(ckpt_path.read_text(encoding="utf-8"))
                if (
                    ckpt.get("schema_version") != CHECKPOINT_SCHEMA_VERSION
                    or ckpt.get("fingerprint_sha256") != fp_hash
                    or ckpt.get("status") != "complete"
                    or ckpt.get("scenario_name") != sc
                    or ckpt.get("seeds") != seeds
                    or ckpt.get("budget_keys") != budget_keys
                ):
                    raise ValueError(f"Incompatible or partial scenario checkpoint: {ckpt_path}")
                out_scenarios[sc] = ckpt["scenario_result"]
                continue

        sc_res = _run_one_scenario(sc, cfg, bugs, emp_rates, projects, eval_use_cache=eval_use_cache)
        out_scenarios[sc] = sc_res

        if checkpoint_dir is not None and manifest is not None and manifest_path is not None:
            ckpt_payload = {
                "schema_version": CHECKPOINT_SCHEMA_VERSION,
                "fingerprint_sha256": fp_hash,
                "scenario_name": sc,
                "status": "complete",
                "n_bugs": len(bugs),
                "n_seeds": len(seeds),
                "seeds": seeds,
                "n_budgets": len(budget_keys),
                "budget_keys": budget_keys,
                "completed_utc": datetime.now(timezone.utc).isoformat(),
                "scenario_result": sc_res,
            }
            _atomic_write_json(_scenario_checkpoint_path(checkpoint_dir, sc), ckpt_payload)
            completed = list(manifest.get("completed_scenarios", []))
            if sc not in completed:
                completed.append(sc)
            manifest["completed_scenarios"] = completed
            manifest["updated_utc"] = datetime.now(timezone.utc).isoformat()
            _atomic_write_json(manifest_path, manifest)

    sw_ckpt_path = checkpoint_dir / "sensitivity_sweeps.json" if checkpoint_dir is not None else None
    if (
        checkpoint_dir is not None
        and manifest is not None
        and resume
        and manifest.get("sensitivity_sweeps_completed")
        and sw_ckpt_path is not None
        and sw_ckpt_path.is_file()
    ):
        sw_ckpt = json.loads(sw_ckpt_path.read_text(encoding="utf-8"))
        if (
            sw_ckpt.get("schema_version") != CHECKPOINT_SCHEMA_VERSION
            or sw_ckpt.get("fingerprint_sha256") != fp_hash
            or sw_ckpt.get("status") != "complete"
        ):
            raise ValueError(f"Incompatible or partial sensitivity sweep checkpoint: {sw_ckpt_path}")
        sweeps_out = sw_ckpt["sensitivity_sweeps"]
    else:
        sweeps_out = _run_sensitivity_sweeps(cfg, bugs, emp_rates, out_scenarios, eval_use_cache=eval_use_cache)
        if checkpoint_dir is not None and manifest is not None and manifest_path is not None and sw_ckpt_path is not None:
            _atomic_write_json(
                sw_ckpt_path,
                {
                    "schema_version": CHECKPOINT_SCHEMA_VERSION,
                    "fingerprint_sha256": fp_hash,
                    "status": "complete",
                    "completed_utc": datetime.now(timezone.utc).isoformat(),
                    "sensitivity_sweeps": sweeps_out,
                },
            )
            manifest["sensitivity_sweeps_completed"] = True
            manifest["updated_utc"] = datetime.now(timezone.utc).isoformat()
            _atomic_write_json(manifest_path, manifest)

    tuning_budget = cfg["lopo_tuning_budget"]
    p5_separate = bool(cfg.get("p5_separate_lopo_tuning", True))
    return {
        "experiment_id": str(cfg["experiment_id"]),
        "is_simulated": True,
        "run_status": "complete",
        "metadata": {
            "git_sha": git_sha,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "checkpoint_schema_version": CHECKPOINT_SCHEMA_VERSION,
            "fingerprint_sha256": fp_hash,
            "datasets": dict(dataset_metadata),
            "n_bugs": len(bugs),
            "n_projects": len(projects),
            "projects": projects,
            "project_bug_counts": project_bug_counts,
            "n_scenario_entries": len(cfg["scenarios"]),
            "n_scenario_families": len(SCENARIO_FAMILIES),
            "lopo_tuning_budget": {
                "primary_budget": float(tuning_budget["primary_budget"]),
                "rerun_budget_cap": float(tuning_budget["rerun_budget_cap"]),
            },
            "p5_shares_p4_thresholds": not p5_separate,
            "ci_level": float(cfg["ci_level"]),
        },
        "statistical_independence_note": cfg["statistical_independence_note"],
        "config": dict(cfg),
        "scenarios": out_scenarios,
        "sensitivity_sweeps": sweeps_out,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="EXP-F-001 runner (requires explicit execution flag).")
    parser.add_argument(
        "--approved-full-run",
        action="store_true",
        help="Explicit safeguard preventing accidental execution before protocol approval.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Explicitly allow replacing an existing output file.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume an interrupted run from validated scenario checkpoints.",
    )
    parser.add_argument(
        "--checkpoint-dir",
        type=Path,
        default=None,
        help="Directory for per-scenario checkpoints (defaults to sibling `.<output>.checkpoints`).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "experiments" / "configurations" / "exp_f_001.yaml",
        help="Path to YAML experiment configuration.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "experiments" / "results" / "exp_f_001_results.json",
        help="Output JSON path.",
    )
    args = parser.parse_args(argv)
    if not args.approved_full_run:
        print("Safeguard: EXP-F-001 execution is gated. Pass --approved-full-run only after review approval.")
        return 2

    if args.output.exists() and not args.overwrite:
        print(f"Refusing to overwrite existing output without --overwrite: {args.output}")
        return 1

    ckpt_dir = args.checkpoint_dir or (args.output.parent / f".{args.output.stem}.checkpoints")
    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    bugs, d4j_parquet = _load_bugs()
    ff_dir = resolve_flakeflagger_dir()
    ff_csv = ff_dir / "test_results.csv"
    ff = load_flakeflagger_dataset(feature_set="full", include_empirical_rates=True)
    flaky_rows = ff.dataframe[ff.dataframe["flaky"] == 1]
    emp_rates = 1.0 - flaky_rows["empirical_pass_rate"].dropna().to_numpy(dtype=float)
    emp_rates = emp_rates[emp_rates > 0.0]

    ds_meta = {
        "defects4j_candidates_path": str(d4j_parquet),
        "defects4j_candidates_sha256": _sha256_file(d4j_parquet),
        "flakeflagger_test_results_path": str(ff_csv),
        "flakeflagger_test_results_sha256": _sha256_file(ff_csv),
    }
    payload = run_experiment(
        cfg,
        bugs,
        emp_rates,
        ds_meta,
        checkpoint_dir=ckpt_dir,
        resume=args.resume,
    )
    _atomic_write_json(args.output, payload)
    print(f"Saved EXP-F-001 results -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
