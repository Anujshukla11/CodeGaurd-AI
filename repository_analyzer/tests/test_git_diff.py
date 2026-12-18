"""Unit tests for repository_analyzer.git_diff."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from git import Actor, Repo
import pytest

from repository_analyzer.git_diff import (
    extract_commit_diff,
    extract_ref_diff,
    get_commit_history_before,
    parse_unified_diff,
)


def test_parse_unified_diff_handles_modify_add_delete_rename_and_binary() -> None:
    diff_text = "\n".join(
        [
            "diff --git a/src/Calc.java b/src/Calc.java",
            "index 1111111..2222222 100644",
            "--- a/src/Calc.java",
            "+++ b/src/Calc.java",
            "@@ -10,2 +10,3 @@",
            "-        return a - b;",
            "+        if (b == 0) throw new IllegalArgumentException();",
            "+        return a / b;",
            "diff --git a/src/NewHelper.java b/src/NewHelper.java",
            "new file mode 100644",
            "--- /dev/null",
            "+++ b/src/NewHelper.java",
            "@@ -0,0 +1,2 @@",
            "+public class NewHelper {",
            "+}",
            "diff --git a/src/Old.java b/src/Old.java",
            "deleted file mode 100644",
            "--- a/src/Old.java",
            "+++ /dev/null",
            "@@ -1,2 +0,0 @@",
            "-class Old {}",
            "-// bye",
            "diff --git a/src/A.java b/src/B.java",
            "similarity index 90%",
            "rename from src/A.java",
            "rename to src/B.java",
            "diff --git a/assets/logo.png b/assets/logo.png",
            "Binary files a/assets/logo.png and b/assets/logo.png differ",
        ]
    )

    files = parse_unified_diff(diff_text)
    assert len(files) == 5

    mod, added, deleted, renamed, binary = files
    assert (mod.path, mod.change_type, mod.additions, mod.deletions) == ("src/Calc.java", "M", 2, 1)
    assert mod.hunks[0].new_line_range == (10, 12)
    assert mod.hunks[0].old_line_range == (10, 11)

    assert (added.path, added.old_path, added.change_type, added.additions) == (
        "src/NewHelper.java",
        None,
        "A",
        2,
    )
    assert (deleted.path, deleted.change_type, deleted.deletions) == ("src/Old.java", "D", 2)
    assert (renamed.path, renamed.old_path, renamed.change_type) == ("src/B.java", "src/A.java", "R")
    assert binary.is_binary and not binary.is_java


def test_parse_unified_diff_empty_returns_empty_list() -> None:
    assert parse_unified_diff("   \n ") == []


def test_extract_commit_and_history_with_temporal_cutoff(tmp_path: Path) -> None:
    repo = Repo.init(tmp_path)
    author = Actor("Dev", "dev@example.com")

    calc = tmp_path / "src" / "Calc.java"
    calc.parent.mkdir(parents=True)
    calc.write_text("public class Calc { int add(int a, int b) { return a + b; } }\n", encoding="utf-8")
    repo.index.add(["src/Calc.java"])
    c1 = repo.index.commit(
        "initial",
        author=author,
        committer=author,
        commit_date=datetime(2025, 1, 1, 10, 0, tzinfo=timezone.utc),
    )

    calc.write_text("public class Calc { int add(int a, int b) { return a + b + 1; } }\n", encoding="utf-8")
    repo.index.add(["src/Calc.java"])
    c2 = repo.index.commit(
        "second",
        author=author,
        committer=author,
        commit_date=datetime(2025, 1, 2, 10, 0, tzinfo=timezone.utc),
    )

    calc.write_text("public class Calc { int add(int a, int b) { return a + b + 2; } }\n", encoding="utf-8")
    repo.index.add(["src/Calc.java"])
    c3 = repo.index.commit(
        "third",
        author=author,
        committer=author,
        commit_date=datetime(2025, 1, 3, 10, 0, tzinfo=timezone.utc),
    )

    # Root commit diff works cleanly
    root_files = extract_commit_diff(tmp_path, c1.hexsha)
    assert len(root_files) == 1
    assert root_files[0].change_type == "A"

    # Ref diff between c1 and c2
    ref_files = extract_ref_diff(tmp_path, c1.hexsha, c2.hexsha)
    assert len(ref_files) == 1
    assert ref_files[0].path == "src/Calc.java"
    assert ref_files[0].additions == 1

    # Strict temporal cutoff: querying before c2 timestamp must ONLY return c1 (no c2 or c3 leakage)
    hist = get_commit_history_before(tmp_path, "src/Calc.java", before_timestamp=int(c2.committed_date))
    assert [h["sha"] for h in hist] == [c1.hexsha]
    assert c3.hexsha not in [h["sha"] for h in hist]


def test_invalid_repo_and_missing_path_raise_explicit_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        extract_commit_diff(tmp_path / "does_not_exist", "HEAD")

    non_git = tmp_path / "plain_dir"
    non_git.mkdir()
    with pytest.raises(ValueError):
        extract_commit_diff(non_git, "HEAD")
