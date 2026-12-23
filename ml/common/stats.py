"""Paired statistical comparisons, effect sizes, bootstrap CIs, and Holm adjustment."""

from __future__ import annotations

import numpy as np
from scipy.stats import wilcoxon


def holm_bonferroni_adjust(p_values: list[float | None]) -> list[float | None]:
    """Apply Holm-Bonferroni step-down adjustment across a family of tests."""
    indexed = [(i, p) for i, p in enumerate(p_values) if p is not None and not np.isnan(p)]
    out: list[float | None] = [None if (p is None or np.isnan(p)) else float(p) for p in p_values]
    m = len(indexed)
    if m == 0:
        return out
    indexed.sort(key=lambda item: float(item[1]))
    running_max = 0.0
    for rank, (orig_idx, p_val) in enumerate(indexed):
        adj = min(1.0, float(p_val) * (m - rank))
        running_max = max(running_max, adj)
        out[orig_idx] = running_max
    return out


def paired_comparison_stats(
    values_a: np.ndarray | list[float],
    values_b: np.ndarray | list[float],
    n_boot: int = 2000,
    seed: int = 42,
    resample_unit: str = "bug_instance",
) -> dict[str, float | int | str | None]:
    """Compute paired summary stats for `A - B` (mean, median, bootstrap 95% CI, Wilcoxon, r).

    Note: The bootstrap CI resamples paired `resample_unit` entries with replacement and
    does NOT capture unobserved cross-repository variance beyond the sampled repositories.
    """
    a = np.asarray(values_a, dtype=float)
    b = np.asarray(values_b, dtype=float)
    if a.shape != b.shape:
        raise ValueError(f"Shape mismatch: values_a={a.shape}, values_b={b.shape}")
    mask = np.isfinite(a) & np.isfinite(b)
    a = a[mask]
    b = b[mask]
    n = len(a)
    if n == 0:
        return {
            "n_pairs": 0,
            "n_nonzero": 0,
            "resample_unit": resample_unit,
            "mean_a": None,
            "mean_b": None,
            "mean_diff": None,
            "median_diff": None,
            "ci_low": None,
            "ci_high": None,
            "wilcoxon_stat": None,
            "wilcoxon_p": None,
            "rank_biserial_r": None,
        }

    diffs = a - b
    nonzero = diffs[diffs != 0.0]
    n_nz = len(nonzero)

    rng = np.random.default_rng(seed)
    boot_means = np.empty(n_boot, dtype=float)
    for idx in range(n_boot):
        sample = rng.integers(0, n, size=n)
        boot_means[idx] = float(diffs[sample].mean())
    ci_lo, ci_hi = np.quantile(boot_means, [0.025, 0.975])

    w_stat: float | None = None
    w_p: float | None = None
    rb_r: float | None = None
    if n_nz >= 1:
        # Compute rank-biserial correlation from signed ranks of nonzero differences
        res = wilcoxon(nonzero, zero_method="wilcox", alternative="two-sided")
        w_stat = float(res.statistic)
        w_p = float(res.pvalue)
        # Rank-biserial correlation: r = (W+ - W-) / (n_nz*(n_nz+1)/2)
        total_rank_sum = n_nz * (n_nz + 1) / 2.0
        # Compute W+ directly so sign matches direction of `A - B`
        abs_order = np.argsort(np.abs(nonzero), kind="mergesort")
        ranks = np.empty(n_nz, dtype=float)
        sorted_abs = np.abs(nonzero)[abs_order]
        i = 0
        while i < n_nz:
            j = i
            while j < n_nz and sorted_abs[j] == sorted_abs[i]:
                j += 1
            avg_rank = 0.5 * ((i + 1) + j)
            ranks[abs_order[i:j]] = avg_rank
            i = j
        w_plus = float(ranks[nonzero > 0.0].sum())
        w_minus = total_rank_sum - w_plus
        rb_r = float((w_plus - w_minus) / total_rank_sum)

    return {
        "n_pairs": int(n),
        "n_nonzero": int(n_nz),
        "resample_unit": resample_unit,
        "mean_a": float(a.mean()),
        "mean_b": float(b.mean()),
        "mean_diff": float(diffs.mean()),
        "median_diff": float(np.median(diffs)),
        "ci_low": float(ci_lo),
        "ci_high": float(ci_hi),
        "wilcoxon_stat": w_stat,
        "wilcoxon_p": w_p,
        "rank_biserial_r": rb_r,
    }

