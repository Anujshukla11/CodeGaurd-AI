"""Build SZZ commit-risk and Defects4J prioritization candidate Parquet tables."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from git import Repo
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmark.defects4j.loader import resolve_defects4j_dir  # noqa: E402
from benchmark.defects4j.szz_and_analyzer import (  # noqa: E402
    build_test_class_candidates_for_bug,
    trace_szz_inducing_commits,
)

PROJECT_REPO_URLS: dict[str, str] = {
    "Csv": "https://github.com/apache/commons-csv.git",
    "Codec": "https://github.com/apache/commons-codec.git",
    "Time": "https://github.com/JodaOrg/joda-time.git",
    "Cli": "https://github.com/apache/commons-cli.git",
    "Lang": "https://github.com/apache/commons-lang.git",
}


def main() -> None:
    d4j_dir = resolve_defects4j_dir()
    trace_dir = d4j_dir / "traces"

    all_szz_commits: list[dict[str, object]] = []
    all_candidates: list[dict[str, object]] = []

    for pid, repo_url in PROJECT_REPO_URLS.items():
        bt_path = trace_dir / f"{pid}_bug_traces.parquet"
        if not bt_path.exists():
            print(f"[{pid}] Missing {bt_path}, skipping.")
            continue

        bt_df = pd.read_parquet(bt_path)
        tmp_bare = Path(tempfile.gettempdir()) / f"cg_bare_{pid}"
        if tmp_bare.exists():
            shutil.rmtree(tmp_bare, ignore_errors=True)

        print(f"[{pid}] Cloning bare repo from {repo_url} ...", flush=True)
        subprocess.run(
            ["git", "clone", "--bare", repo_url, str(tmp_bare)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        try:
            repo = Repo(tmp_bare)
            fix_shas = set(bt_df["revision_fixed"].astype(str))
            inducing_shas: set[str] = set()
            blob_cache: dict = {}

            # 1. Run precise SZZ + extract static AST/graph candidate features for every bug
            for _, row in bt_df.iterrows():
                bug_sha = str(row["revision_buggy"])
                fix_sha = str(row["revision_fixed"])
                patch_txt = str(row["minimized_patch"] or row["fix_commit_diff"] or "")

                try:
                    shas = trace_szz_inducing_commits(tmp_bare, bug_sha, fix_sha, patch_txt)
                    inducing_shas.update(shas)
                except Exception as exc:
                    print(f"  [{pid} bug {row['bug_id']}] SZZ warn: {exc}")

                try:
                    cands = build_test_class_candidates_for_bug(repo, row.to_dict(), blob_cache)
                    all_candidates.extend(cands)
                except Exception as exc:
                    print(f"  [{pid} bug {row['bug_id']}] candidate warn: {exc}")

            # 2. Sample clean commits uniformly across the exact Defects4J timeline window
            bug_dates = pd.to_datetime(bt_df["date_fixed"], format="mixed", utc=True)
            min_ts = int(bug_dates.min().timestamp()) - 365 * 86400
            max_ts = int(bug_dates.max().timestamp()) + 30 * 86400

            log_lines = subprocess.check_output(
                [
                    "git",
                    "--git-dir",
                    str(tmp_bare),
                    "log",
                    "--all",
                    "--no-merges",
                    f"--since=@{min_ts}",
                    f"--until=@{max_ts}",
                    "--format=%H|%ct|%ae|%s",
                ],
                text=True,
                errors="replace",
            ).splitlines()

            clean_pool: list[tuple[str, int, str, str]] = []
            inducing_rows: list[tuple[str, int, str, str]] = []
            seen_shas: set[str] = set()

            for line in log_lines:
                parts = line.split("|", 3)
                if len(parts) < 4:
                    continue
                sha, ts_s, email, subj = parts
                if sha in seen_shas or sha in fix_shas:
                    continue
                seen_shas.add(sha)
                ts_val = int(ts_s)
                if sha in inducing_shas:
                    inducing_rows.append((sha, ts_val, email, subj))
                else:
                    clean_pool.append((sha, ts_val, email, subj))

            # Include any inducing SHAs older than min_ts too
            for sha in sorted(inducing_shas - seen_shas):
                meta_line = subprocess.run(
                    ["git", "--git-dir", str(tmp_bare), "show", "-s", "--format=%H|%ct|%ae|%s", sha],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    errors="replace",
                )
                if meta_line.returncode == 0 and "|" in meta_line.stdout:
                    s, ts_s, email, subj = meta_line.stdout.strip().split("|", 3)
                    inducing_rows.append((s, int(ts_s), email, subj))

            # Uniform stride sampling across clean_pool (~4x inducing count, capped at 250)
            target_clean = min(len(clean_pool), max(80, len(inducing_rows) * 4, 150))
            if target_clean > 0 and len(clean_pool) > target_clean:
                step = len(clean_pool) / target_clean
                sampled_clean = [clean_pool[int(i * step)] for i in range(target_clean)]
            else:
                sampled_clean = clean_pool

            def _fetch_diff(sha_val: str) -> str:
                has_par = (
                    subprocess.run(
                        ["git", "--git-dir", str(tmp_bare), "rev-parse", "--verify", f"{sha_val}~1"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    ).returncode
                    == 0
                )
                if not has_par:
                    return ""
                return subprocess.check_output(
                    ["git", "--git-dir", str(tmp_bare), "diff", "--unified=0", "--no-color", f"{sha_val}~1", sha_val],
                    text=True,
                    errors="replace",
                )[:50000]

            for sha, ts_val, email, subj in inducing_rows:
                all_szz_commits.append(
                    {
                        "project": pid,
                        "sha": sha,
                        "committed_ts": ts_val,
                        "author_email": email,
                        "subject": subj,
                        "is_buggy_commit": 1,
                        "diff_unified": _fetch_diff(sha),
                    }
                )
            for sha, ts_val, email, subj in sampled_clean:
                all_szz_commits.append(
                    {
                        "project": pid,
                        "sha": sha,
                        "committed_ts": ts_val,
                        "author_email": email,
                        "subject": subj,
                        "is_buggy_commit": 0,
                        "diff_unified": _fetch_diff(sha),
                    }
                )
            print(
                f"[{pid}] Done: {len(bt_df)} bugs scored | SZZ inducing={len(inducing_rows)}, clean={len(sampled_clean)}",
                flush=True,
            )
        finally:
            shutil.rmtree(tmp_bare, ignore_errors=True)

    commits_out = trace_dir / "szz_commits.parquet"
    cands_out = trace_dir / "prioritization_candidates.parquet"
    pd.DataFrame(all_szz_commits).to_parquet(commits_out, index=False)
    pd.DataFrame(all_candidates).to_parquet(cands_out, index=False)
    print(f"\nSaved {len(all_szz_commits)} SZZ commits -> {commits_out}")
    print(f"Saved {len(all_candidates)} test-bug candidates -> {cands_out}")


if __name__ == "__main__":
    main()
