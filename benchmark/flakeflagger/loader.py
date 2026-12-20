"""Loader and schema validator for the FlakeFlagger ICSE 2021 benchmark dataset."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

import pandas as pd

STATIC_FEATURE_COLUMNS: tuple[str, ...] = (
    "assertion-roulette",
    "conditional-test-logic",
    "eager-test",
    "fire-and-forget",
    "indirect-testing",
    "mystery-guest",
    "resource-optimism",
    "test-run-war",
    "testLength",
    "numAsserts",
    "num_third_party_libs",
)

DYNAMIC_FEATURE_COLUMNS: tuple[str, ...] = (
    "numCoveredLines",
    "ExecutionTime",
    "projectSourceLinesCovered",
    "projectSourceClassesCovered",
)

HISTORICAL_CHURN_COLUMNS: tuple[str, ...] = (
    "hIndexModificationsPerCoveredLine_window5",
    "hIndexModificationsPerCoveredLine_window10",
    "hIndexModificationsPerCoveredLine_window25",
    "hIndexModificationsPerCoveredLine_window50",
    "hIndexModificationsPerCoveredLine_window75",
    "hIndexModificationsPerCoveredLine_window100",
    "hIndexModificationsPerCoveredLine_window500",
    "hIndexModificationsPerCoveredLine_window10000",
)

FULL_FEATURE_COLUMNS: tuple[str, ...] = (
    STATIC_FEATURE_COLUMNS + DYNAMIC_FEATURE_COLUMNS + HISTORICAL_CHURN_COLUMNS
)

ID_COLUMNS: tuple[str, ...] = ("test_name", "project", "testClassName", "testMethodName")
TARGET_COLUMN = "flaky"


@dataclass(frozen=True)
class FlakeFlaggerDataset:
    """Validated FlakeFlagger tabular dataset split into features, labels, and project groups."""

    dataframe: pd.DataFrame
    feature_columns: tuple[str, ...]
    target_column: str = TARGET_COLUMN
    group_column: str = "project"

    @property
    def X(self) -> pd.DataFrame:
        """Feature matrix DataFrame."""
        return self.dataframe[list(self.feature_columns)].copy()

    @property
    def y(self) -> pd.Series:
        """Binary flakiness label Series (1 = flaky, 0 = non-flaky)."""
        return self.dataframe[self.target_column].astype(int).copy()

    @property
    def groups(self) -> pd.Series:
        """Project identifier Series for strict GroupKFold splitting."""
        return self.dataframe[self.group_column].astype(str).copy()


def resolve_flakeflagger_dir(data_dir: str | Path | None = None) -> Path:
    """Locate the directory containing FlakeFlagger CSV files without hardcoded user paths."""
    if data_dir is not None:
        explicit = Path(data_dir)
        if not (explicit / "processed_data.csv").exists():
            raise FileNotFoundError(
                f"Could not find processed_data.csv in explicit data_dir: {explicit}"
            )
        return explicit

    candidates: list[Path] = []
    env_dir = os.environ.get("DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / "flakeflagger")
        candidates.append(Path(env_dir))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "codeguard-ai" / "data" / "flakeflagger")

    for cand in candidates:
        if (cand / "processed_data.csv").exists():
            return cand

    searched = ", ".join(str(c) for c in candidates) or "(none configured)"
    raise FileNotFoundError(
        f"Could not find FlakeFlagger processed_data.csv. Searched: {searched}"
    )


def _join_empirical_rates(df: pd.DataFrame, results_csv: Path) -> pd.DataFrame:
    """Attach 10,000-run empirical pass/fail counts from test_results.csv safely (1:1 exact match)."""
    res = pd.read_csv(results_csv)
    required_res = {"Project", "Test", "NumFailingRuns", "NumPassingRuns", "IsFlaky"}
    missing = required_res - set(res.columns)
    if missing:
        raise ValueError(f"Missing columns in {results_csv}: {sorted(missing)}")

    proc_projects = df["project"].unique()
    proj_map: dict[str, str] = {}
    for rp in res["Project"].unique():
        rp_low = str(rp).lower()
        for pp in proc_projects:
            if rp_low.endswith(str(pp).lower()):
                proj_map[str(rp)] = str(pp)
                break

    res_mapped = res[res["Project"].isin(proj_map)].copy()
    res_mapped["_proj"] = res_mapped["Project"].map(proj_map)
    res_mapped["_key"] = res_mapped["_proj"] + "::" + res_mapped["Test"].astype(str)
    # Deduplicate conservatively by taking worst-case (max NumFailingRuns) if exact key ever collides
    res_agg = (
        res_mapped.groupby("_key", as_index=False)[["NumFailingRuns", "NumPassingRuns", "IsFlaky"]]
        .max()
    )

    out = df.copy()
    out["_key"] = (
        out["project"].astype(str)
        + "::"
        + out["testClassName"].astype(str)
        + "#"
        + out["testMethodName"].astype(str)
    )
    out = out.merge(res_agg, on="_key", how="left").drop(columns=["_key"])
    total_runs = out["NumFailingRuns"].fillna(0) + out["NumPassingRuns"].fillna(0)
    out["empirical_pass_rate"] = (
        out["NumPassingRuns"] / total_runs.where(total_runs > 0)
    )
    return out


def load_flakeflagger_dataset(
    data_dir: str | Path | None = None,
    feature_set: str = "full",
    include_empirical_rates: bool = True,
) -> FlakeFlaggerDataset:
    """Load and validate FlakeFlagger processed_data.csv for GroupKFold evaluation.

    Args:
        data_dir: Directory containing `processed_data.csv` (and optionally `test_results.csv`).
        feature_set: `"full"` (all 23 features), `"static"` (11 static test/smell features),
            or `"static_plus_churn"` (19 pre-execution features without ExecutionTime/coverage).
        include_empirical_rates: Whether to join 10,000-run counts from `test_results.csv`
            when present (never included in `feature_columns`, kept strictly for analysis).
    """
    ff_dir = resolve_flakeflagger_dir(data_dir)
    proc_path = ff_dir / "processed_data.csv"
    df = pd.read_csv(proc_path)

    feature_sets = {
        "full": FULL_FEATURE_COLUMNS,
        "static": STATIC_FEATURE_COLUMNS,
        "static_plus_churn": STATIC_FEATURE_COLUMNS + HISTORICAL_CHURN_COLUMNS,
    }
    if feature_set not in feature_sets:
        raise ValueError(f"Unknown feature_set '{feature_set}'. Choose from {sorted(feature_sets)}")
    selected_cols = feature_sets[feature_set]

    required = set(ID_COLUMNS) | {TARGET_COLUMN} | set(selected_cols)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing expected columns in {proc_path}: {sorted(missing)}")

    if "Unnamed: 0" in df.columns:
        df = df.drop(columns=["Unnamed: 0"])

    results_path = ff_dir / "test_results.csv"
    if include_empirical_rates and results_path.exists():
        df = _join_empirical_rates(df, results_path)

    return FlakeFlaggerDataset(dataframe=df, feature_columns=selected_cols)

