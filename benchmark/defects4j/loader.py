"""Loader and validator for Defects4J metadata CSVs and Colab trace exports."""

from __future__ import annotations

from dataclasses import dataclass
import glob
import os
from pathlib import Path

import pandas as pd

REQUIRED_METADATA_COLUMNS: tuple[str, ...] = (
    "bug.id",
    "revision.id.buggy",
    "revision.id.fixed",
    "revision.date.buggy",
    "revision.date.fixed",
    "report.id",
    "classes.modified",
)


@dataclass(frozen=True)
class Defects4JMetadata:
    """Normalized table of Defects4J active bugs across projects."""

    dataframe: pd.DataFrame

    @property
    def projects(self) -> tuple[str, ...]:
        """Sorted tuple of unique project identifiers."""
        return tuple(sorted(self.dataframe["project"].unique().tolist()))

    def for_project(self, project_id: str) -> pd.DataFrame:
        """Return bug metadata sorted chronologically by fixed revision date."""
        sub = self.dataframe[self.dataframe["project"] == project_id].copy()
        if sub.empty:
            raise ValueError(f"Project '{project_id}' not found in Defects4J metadata.")
        return sub.sort_values("fixed_timestamp", kind="mergesort").reset_index(drop=True)


def resolve_defects4j_dir(data_dir: str | Path | None = None) -> Path:
    """Locate the directory containing Defects4J exports without hardcoded user paths."""
    if data_dir is not None:
        explicit = Path(data_dir)
        if not (explicit / "metadata").exists():
            raise FileNotFoundError(
                f"Could not find 'metadata' directory in explicit data_dir: {explicit}"
            )
        return explicit

    candidates: list[Path] = []
    env_dir = os.environ.get("DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / "defects4j")
        candidates.append(Path(env_dir))
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "codeguard-ai" / "data" / "defects4j")

    for cand in candidates:
        if (cand / "metadata").exists():
            return cand

    searched = ", ".join(str(c) for c in candidates) or "(none configured)"
    raise FileNotFoundError(
        f"Could not find Defects4J metadata directory. Searched: {searched}"
    )


def load_defects4j_metadata(data_dir: str | Path | None = None) -> Defects4JMetadata:
    """Load and validate all `metadata/*_bugs.csv` files exported from Defects4J."""
    d4j_dir = resolve_defects4j_dir(data_dir)
    csv_paths = sorted(glob.glob(str(d4j_dir / "metadata" / "*_bugs.csv")))
    if not csv_paths:
        raise FileNotFoundError(f"No '*_bugs.csv' files found in {d4j_dir / 'metadata'}")

    frames: list[pd.DataFrame] = []
    for path_str in csv_paths:
        path = Path(path_str)
        project_id = path.name.replace("_bugs.csv", "")
        df = pd.read_csv(path)
        missing = set(REQUIRED_METADATA_COLUMNS) - set(df.columns)
        if missing:
            raise ValueError(f"Missing expected columns in {path}: {sorted(missing)}")
        df["project"] = project_id
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    combined["bug_id"] = combined["bug.id"].astype(int)
    combined["buggy_dt"] = pd.to_datetime(
        combined["revision.date.buggy"], format="mixed", utc=True, errors="coerce"
    )
    combined["fixed_dt"] = pd.to_datetime(
        combined["revision.date.fixed"], format="mixed", utc=True, errors="coerce"
    )

    combined["fixed_timestamp"] = (combined["fixed_dt"].astype("int64") // 10**9).astype(int)
    combined["modified_classes_list"] = (
        combined["classes.modified"]
        .fillna("")
        .astype(str)
        .apply(lambda s: tuple(c.strip() for c in s.split(";") if c.strip()))
    )
    combined["num_modified_classes"] = combined["modified_classes_list"].apply(len)

    return Defects4JMetadata(dataframe=combined)


def load_pilot_summary(data_dir: str | Path | None = None) -> pd.DataFrame:
    """Load `pilot_summary.parquet` exported by the Colab pilot extractor."""
    d4j_dir = resolve_defects4j_dir(data_dir)
    pq_path = d4j_dir / "pilot_summary.parquet"
    if not pq_path.exists():
        raise FileNotFoundError(f"Could not find pilot_summary.parquet at {pq_path}")
    return pd.read_parquet(pq_path)
