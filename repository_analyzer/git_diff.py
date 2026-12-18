"""Git diff extraction and leak-safe commit history helpers."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from git import GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo

from repository_analyzer.models import ChangedFile, DiffHunk

logger = logging.getLogger(__name__)

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_GIT_EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _normalize_git_path(raw: str) -> str:
    """Normalize git diff path strings (strip optional quotes and normalize slashes)."""
    cleaned = raw.strip()
    if cleaned.startswith('"') and cleaned.endswith('"'):
        cleaned = cleaned[1:-1]
    return cleaned.replace("\\", "/")


def parse_unified_diff(diff_text: str) -> list[ChangedFile]:
    """Parse unified diff text (generated with -U0 or -U3) into ChangedFile records.

    Handles added, modified, deleted, renamed, and binary files cleanly.
    """
    if not diff_text.strip():
        return []

    files: list[ChangedFile] = []
    lines = diff_text.splitlines()
    idx = 0
    n = len(lines)

    while idx < n:
        line = lines[idx]
        m = _DIFF_GIT_RE.match(line)
        if not m:
            idx += 1
            continue

        old_path_hdr = _normalize_git_path(m.group(1))
        new_path_hdr = _normalize_git_path(m.group(2))
        idx += 1

        change_type = "M"
        old_path: str | None = old_path_hdr
        new_path = new_path_hdr
        is_binary = False
        hunks: list[DiffHunk] = []
        total_adds = 0
        total_dels = 0

        # Parse per-file metadata headers until next diff --git or hunk @@
        while idx < n and not lines[idx].startswith("diff --git "):
            cur = lines[idx]
            if cur.startswith("@@ "):
                break
            if cur.startswith("new file mode "):
                change_type = "A"
                old_path = None
            elif cur.startswith("deleted file mode "):
                change_type = "D"
            elif cur.startswith("rename from "):
                change_type = "R"
                old_path = _normalize_git_path(cur[len("rename from ") :])
            elif cur.startswith("rename to "):
                change_type = "R"
                new_path = _normalize_git_path(cur[len("rename to ") :])
            elif cur.startswith("--- /dev/null"):
                change_type = "A"
                old_path = None
            elif cur.startswith("+++ /dev/null"):
                change_type = "D"
            elif cur.startswith("Binary files ") or cur.startswith("GIT binary patch"):
                is_binary = True
            idx += 1

        # Parse hunks for this file
        while idx < n and not lines[idx].startswith("diff --git "):
            cur = lines[idx]
            hm = _HUNK_HEADER_RE.match(cur)
            if not hm:
                idx += 1
                continue

            old_start = int(hm.group(1))
            old_count = int(hm.group(2)) if hm.group(2) is not None else 1
            new_start = int(hm.group(3))
            new_count = int(hm.group(4)) if hm.group(4) is not None else 1
            idx += 1

            added_lines: list[str] = []
            deleted_lines: list[str] = []
            while idx < n and not lines[idx].startswith(("diff --git ", "@@ ")):
                hline = lines[idx]
                if hline.startswith("+") and not hline.startswith("+++ "):
                    added_lines.append(hline[1:])
                    total_adds += 1
                elif hline.startswith("-") and not hline.startswith("--- "):
                    deleted_lines.append(hline[1:])
                    total_dels += 1
                idx += 1

            hunks.append(
                DiffHunk(
                    old_start=old_start,
                    old_count=old_count,
                    new_start=new_start,
                    new_count=new_count,
                    added_lines=tuple(added_lines),
                    deleted_lines=tuple(deleted_lines),
                )
            )

        files.append(
            ChangedFile(
                path=new_path if change_type != "D" else (old_path or new_path),
                old_path=old_path,
                change_type=change_type,
                additions=total_adds,
                deletions=total_dels,
                hunks=tuple(hunks),
                is_binary=is_binary,
            )
        )

    return files


def _open_repo(repo_path: str | Path) -> Repo:
    """Open a Git repository safely with explicit error messages."""
    path = Path(repo_path)
    if not path.exists():
        raise FileNotFoundError(f"Repository path does not exist: {path}")
    try:
        return Repo(path, search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise ValueError(f"Path is not a valid Git repository: {path}") from exc


def extract_ref_diff(
    repo_path: str | Path,
    base_ref: str,
    head_ref: str = "HEAD",
) -> list[ChangedFile]:
    """Extract parsed ChangedFile entries between base_ref and head_ref."""
    repo = _open_repo(repo_path)
    try:
        diff_text = repo.git.diff(base_ref, head_ref, "--unified=0", "--no-color", "--find-renames")
    except GitCommandError as exc:
        raise ValueError(f"Failed to diff {base_ref}..{head_ref} in {repo_path}: {exc}") from exc
    return parse_unified_diff(diff_text)


def extract_commit_diff(repo_path: str | Path, commit_sha: str) -> list[ChangedFile]:
    """Extract parsed ChangedFile entries introduced by commit_sha relative to its first parent.

    Safely handles root/initial commits (commits with zero parents) using git's empty tree.
    """
    repo = _open_repo(repo_path)
    try:
        commit = repo.commit(commit_sha)
    except Exception as exc:
        raise ValueError(f"Invalid commit '{commit_sha}' in {repo_path}: {exc}") from exc

    if commit.parents:
        base_ref = commit.parents[0].hexsha
        return extract_ref_diff(repo_path, base_ref, commit.hexsha)

    try:
        diff_text = repo.git.diff(_GIT_EMPTY_TREE_SHA, commit.hexsha, "--unified=0", "--no-color")
    except GitCommandError as exc:
        raise ValueError(f"Failed to diff root commit {commit_sha}: {exc}") from exc
    return parse_unified_diff(diff_text)


def get_commit_history_before(
    repo_path: str | Path,
    file_path: str,
    before_timestamp: int,
    max_commits: int = 500,
) -> list[dict[str, object]]:
    """Return strictly past commits touching file_path before before_timestamp.

    Enforces strict inequality `committed_date < before_timestamp` to prevent
    temporal leakage when computing historical change-frequency features.
    """
    repo = _open_repo(repo_path)
    normalized = _normalize_git_path(file_path)
    history: list[dict[str, object]] = []
    for commit in repo.iter_commits(paths=normalized, max_count=max_commits):
        if int(commit.committed_date) < before_timestamp:
            history.append(
                {
                    "sha": commit.hexsha,
                    "committed_date": int(commit.committed_date),
                    "author_email": commit.author.email if commit.author else "",
                    "summary": commit.summary,
                }
            )
    return history
