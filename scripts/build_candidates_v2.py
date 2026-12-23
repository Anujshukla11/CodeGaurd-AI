"""Rebuild prioritization candidate table using upgraded T-016 `repository_analyzer` v2.

Preserves `prioritization_candidates.parquet` (v1) completely untouched for `EXP-P-001`.
Writes `%LOCALAPPDATA%/codeguard-ai/data/defects4j/traces/prioritization_candidates_v2.parquet`.
"""

from __future__ import annotations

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
from benchmark.defects4j.szz_and_analyzer import build_test_class_candidates_for_bug  # noqa: E402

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
    all_rows: list[dict[str, object]] = []

    for pid, repo_url in PROJECT_REPO_URLS.items():
        bt_path = trace_dir / f"{pid}_bug_traces.parquet"
        if not bt_path.exists():
            print(f"[{pid}] Missing {bt_path}, skipping.")
            continue

        bt_df = pd.read_parquet(bt_path)
        tmp_bare = Path(tempfile.gettempdir()) / f"cg_bare_cand_v2_{pid}"
        if tmp_bare.exists():
            shutil.rmtree(tmp_bare, ignore_errors=True)

        print(f"[{pid}] Cloning bare repo ...", flush=True)
        subprocess.run(
            ["git", "clone", "--bare", repo_url, str(tmp_bare)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            repo = Repo(tmp_bare)
            blob_cache: dict = {}
            proj_count = 0
            for _, row in bt_df.iterrows():
                try:
                    cands = build_test_class_candidates_for_bug(
                        repo, row.to_dict(), blob_cache, risk_score=1.0
                    )
                    all_rows.extend(cands)
                    proj_count += len(cands)
                except Exception as exc:
                    print(f"  [{pid} bug {row['bug_id']}] warn: {exc}", flush=True)
            print(f"[{pid}] Built {proj_count} v2 candidates across {len(bt_df)} bugs", flush=True)
        finally:
            shutil.rmtree(tmp_bare, ignore_errors=True)

    df = pd.DataFrame(all_rows)
    out_path = trace_dir / "prioritization_candidates_v2.parquet"
    df.to_parquet(out_path, index=False)

    pre = df[df["is_pre_existing_trigger"] == 1]
    non = df[df["is_pre_existing_trigger"] == 0]
    print(f"\nSaved {len(df)} v2 candidate pairs -> {out_path}")
    print(
        f"v2 static_relevance > 0: pre_existing_triggers={float((pre['static_relevance']>0).mean()):.1%} "
        f"(miss={int((pre['static_relevance']==0).sum())}), non_triggers={float((non['static_relevance']>0).mean()):.1%}"
    )


if __name__ == "__main__":
    main()

