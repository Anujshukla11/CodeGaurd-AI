"""Unit tests for benchmark.flakeflagger.loader."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from benchmark.flakeflagger.loader import (
    FULL_FEATURE_COLUMNS,
    STATIC_FEATURE_COLUMNS,
    load_flakeflagger_dataset,
)


def _write_synthetic_flakeflagger(dir_path: Path) -> None:
    rows = []
    res_rows = []
    for proj, idx, flaky, missing_len in [
        ("proj-a", 1, 0, False),
        ("proj-a", 2, 1, True),
        ("proj-b", 3, 0, False),
        ("proj-b", 4, 1, False),
    ]:
        row = {
            "Unnamed: 0": idx,
            "test_name": f"pkg.testclass{idx}.m{idx}",
            "project": proj,
            "testClassName": f"pkg.TestClass{idx}",
            "testMethodName": f"m{idx}",
            "flaky": flaky,
        }
        for col in FULL_FEATURE_COLUMNS:
            row[col] = 1.0
        if missing_len:
            row["testLength"] = float("nan")
        rows.append(row)
        res_rows.append(
            {
                "Project": f"org-{proj}",
                "Test": f"pkg.TestClass{idx}#m{idx}",
                "IsFlaky": flaky,
                "NumFailingRuns": 5 if flaky else 0,
                "NumPassingRuns": 9995 if flaky else 10000,
            }
        )

    pd.DataFrame(rows).to_csv(dir_path / "processed_data.csv", index=False)
    pd.DataFrame(res_rows).to_csv(dir_path / "test_results.csv", index=False)


def test_load_flakeflagger_dataset_feature_sets_and_join(tmp_path: Path) -> None:
    _write_synthetic_flakeflagger(tmp_path)

    full_ds = load_flakeflagger_dataset(data_dir=tmp_path, feature_set="full")
    assert full_ds.X.shape == (4, len(FULL_FEATURE_COLUMNS))
    assert full_ds.y.sum() == 2
    assert list(full_ds.groups.unique()) == ["proj-a", "proj-b"]
    assert "empirical_pass_rate" in full_ds.dataframe.columns
    assert full_ds.dataframe["empirical_pass_rate"].iloc[0] == pytest.approx(1.0)
    assert full_ds.dataframe["empirical_pass_rate"].iloc[1] == pytest.approx(0.9995)

    static_ds = load_flakeflagger_dataset(data_dir=tmp_path, feature_set="static")
    assert static_ds.X.shape == (4, len(STATIC_FEATURE_COLUMNS))


def test_load_flakeflagger_dataset_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_flakeflagger_dataset(data_dir=tmp_path)

    (tmp_path / "processed_data.csv").write_text("project,flaky\np1,0\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_flakeflagger_dataset(data_dir=tmp_path, feature_set="invalid_set")
    with pytest.raises(ValueError):
        load_flakeflagger_dataset(data_dir=tmp_path, feature_set="static")

