"""Unit tests for benchmark.defects4j.szz_and_analyzer."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from git import Actor, Repo

from benchmark.defects4j.szz_and_analyzer import (
    build_test_class_candidates_for_bug,
    extract_blame_target_lines,
    is_meaningful_code_line,
    parse_numstat_output,
    trace_szz_inducing_commits,
)


def test_extract_blame_target_lines_ignores_context_lines() -> None:
    patch = "\n".join(
        [
            "diff --git a/src/Calc.java b/src/Calc.java",
            "--- a/src/Calc.java",
            "+++ b/src/Calc.java",
            "@@ -10,7 +10,7 @@",
            " // context 10",
            " // context 11",
            " // context 12",
            "-int bad = a - b;",
            "+int good = a + b;",
            " // context 14",
            " // context 15",
            " // context 16",
        ]
    )
    targets = extract_blame_target_lines(patch)
    # Only line 13 (deleted line) should be blamed, NOT context lines 10-12 or 14-16
    assert targets == {"src/Calc.java": [(13, 13)]}


def test_szz_v2_filters_comments_braces_pure_insertions_and_parses_numstat() -> None:
    assert is_meaningful_code_line("int x = 1;") is True
    assert is_meaningful_code_line("   // comment") is False
    assert is_meaningful_code_line("   * javadoc line") is False
    assert is_meaningful_code_line("   import java.util.List;") is False
    assert is_meaningful_code_line("   };") is False
    assert is_meaningful_code_line("   ") is False

    patch = "\n".join(
        [
            "diff --git a/src/Calc.java b/src/Calc.java",
            "--- a/src/Calc.java",
            "+++ b/src/Calc.java",
            "@@ -1,4 +1,4 @@",
            "-// old comment",
            "-",
            "-{",
            "-import java.io.IOException;",
            "@@ -10,0 +10,2 @@",
            "+if (x == null) return 0;",
            "+int y = x;",
        ]
    )
    # v2 default drops comment/blank/brace/import lines AND pure-insertion anchor lines
    assert extract_blame_target_lines(patch) == {}
    # v1-compatible flags still blame deleted non-code + pure-insertion anchor lines for comparison
    v1_targets = extract_blame_target_lines(patch, filter_non_code=False, include_pure_insertions=True)
    assert v1_targets == {"src/Calc.java": [(1, 4), (10, 10)]}

    numstat = "\n".join(
        [
            "10\t2\tsrc/main/java/A.java",
            "4\t0\tsrc/test/java/ATest.java",
            "-\t-\tassets/logo.png",
        ]
    )
    parsed = parse_numstat_output(numstat)
    assert parsed["lines_added"] == 14.0
    assert parsed["lines_deleted"] == 2.0
    assert parsed["total_churn"] == 16.0
    assert parsed["num_files_changed"] == 3.0
    assert parsed["num_prod_java_files_changed"] == 1.0
    assert parsed["num_test_files_changed"] == 1.0
    assert parsed["change_entropy"] > 0.0
    assert parsed["touched_files"] == (
        "src/main/java/A.java",
        "src/test/java/ATest.java",
        "assets/logo.png",
    )


def test_trace_szz_and_candidate_extraction_on_temp_repo(tmp_path: Path) -> None:
    repo = Repo.init(tmp_path)
    author = Actor("Dev", "dev@example.com")
    src = tmp_path / "src/main/java/com/ex/Calc.java"
    tst = tmp_path / "src/test/java/com/ex/CalcTest.java"
    src.parent.mkdir(parents=True)
    tst.parent.mkdir(parents=True)

    src.write_text(
        "package com.ex;\npublic class Calc {\n  public int f() {\n    return 1;\n  }\n}\n",
        encoding="utf-8",
    )
    tst.write_text(
        "package com.ex;\nimport org.junit.Test;\npublic class CalcTest {\n  @Test public void testF() { new Calc().f(); }\n}\n",
        encoding="utf-8",
    )
    repo.index.add(["src/main/java/com/ex/Calc.java", "src/test/java/com/ex/CalcTest.java"])
    c_intro = repo.index.commit(
        "introduce bug",
        author=author,
        committer=author,
        commit_date=datetime(2020, 1, 1, 10, 0, tzinfo=timezone.utc),
    )

    # Unrelated touch in another file
    other = tmp_path / "README.md"
    other.write_text("docs\n", encoding="utf-8")
    repo.index.add(["README.md"])
    c_bug_rev = repo.index.commit(
        "docs before fix",
        author=author,
        committer=author,
        commit_date=datetime(2020, 1, 2, 10, 0, tzinfo=timezone.utc),
    )

    # Fix commit modifies line 4 in Calc.java
    src.write_text(
        "package com.ex;\npublic class Calc {\n  public int f() {\n    return 2;\n  }\n}\n",
        encoding="utf-8",
    )
    repo.index.add(["src/main/java/com/ex/Calc.java"])
    c_fix = repo.index.commit(
        "fix Calc.f",
        author=author,
        committer=author,
        commit_date=datetime(2020, 1, 3, 10, 0, tzinfo=timezone.utc),
    )
    patch_txt = repo.git.diff(c_bug_rev.hexsha, c_fix.hexsha, "--no-color")

    shas = trace_szz_inducing_commits(tmp_path / ".git", c_bug_rev.hexsha, c_fix.hexsha, patch_txt)
    assert shas == {c_intro.hexsha}

    candidates = build_test_class_candidates_for_bug(
        repo=repo,
        bug_row={
            "project": "Demo",
            "bug_id": 1,
            "revision_buggy": c_bug_rev.hexsha,
            "minimized_patch": patch_txt,
            "classes_modified": "com.ex.Calc",
            "trigger_tests": "com.ex.CalcTest::testF",
            "pre_existing_trigger_classes": "com.ex.CalcTest",
            "relevant_test_classes": "com.ex.CalcTest",
            "class_timings_json": '{"com.ex.CalcTest": 0.05}',
        },
        blob_cache={},
    )
    assert len(candidates) == 1
    assert candidates[0]["test_class"] == "com.ex.CalcTest"
    assert candidates[0]["static_relevance"] > 0.5
    assert candidates[0]["is_trigger_class"] == 1
    assert candidates[0]["is_pre_existing_trigger"] == 1

