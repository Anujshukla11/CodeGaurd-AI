"""Unit tests for benchmark.defects4j.loader."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from benchmark.defects4j.loader import load_defects4j_metadata, load_pilot_summary


def _write_synthetic_defects4j(root: Path) -> None:
    meta = root / "metadata"
    meta.mkdir(parents=True)
    pd.DataFrame(
        [
            {
                "bug.id": 1,
                "revision.id.buggy": "aaa111",
                "revision.id.fixed": "bbb222",
                "revision.date.buggy": "2013-07-07 22:07:46 +0000",
                "revision.date.fixed": "2013-07-26 01:03:52 +0000",
                "report.id": "LANG-747",
                "classes.modified": "org.example.A;org.example.B",
            },
            {
                "bug.id": 3,
                "revision.id.buggy": "ccc333",
                "revision.id.fixed": "ddd444",
                "revision.date.buggy": "2013-05-16 23:34:36 +0000",
                "revision.date.fixed": "2013-05-19 10:22:13 +0000",
                "report.id": "LANG-693",
                "classes.modified": "org.example.A",
            },
        ]
    ).to_csv(meta / "Lang_bugs.csv", index=False)

    pd.DataFrame(
        [
            {
                "project": "Lang",
                "bug_id": 1,
                "num_trigger_tests": 1,
                "num_relevant_test_classes": 4,
                "num_all_test_classes": 113,
                "trigger_tests": "org.example.ATest::testOne",
            }
        ]
    ).to_parquet(root / "pilot_summary.parquet", index=False)


def test_load_defects4j_metadata_chronological_sort_and_classes(tmp_path: Path) -> None:
    _write_synthetic_defects4j(tmp_path)
    meta = load_defects4j_metadata(data_dir=tmp_path)
    assert meta.projects == ("Lang",)
    lang = meta.for_project("Lang")
    # Bug 3 (May 2013) precedes Bug 1 (July 2013) chronologically
    assert list(lang["bug_id"]) == [3, 1]
    assert list(lang["num_modified_classes"]) == [1, 2]
    assert lang.loc[1, "modified_classes_list"] == ("org.example.A", "org.example.B")

    pilot = load_pilot_summary(data_dir=tmp_path)
    assert len(pilot) == 1
    assert pilot.loc[0, "project"] == "Lang"


def test_load_defects4j_validation_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_defects4j_metadata(data_dir=tmp_path)

    meta = tmp_path / "metadata"
    meta.mkdir()
    with pytest.raises(FileNotFoundError):
        load_defects4j_metadata(data_dir=tmp_path)

    pd.DataFrame([{"bug.id": 1}]).to_csv(meta / "Broken_bugs.csv", index=False)
    with pytest.raises(ValueError):
        load_defects4j_metadata(data_dir=tmp_path)

    with pytest.raises(FileNotFoundError):
        load_pilot_summary(data_dir=tmp_path)

