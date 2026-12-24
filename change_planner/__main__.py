"""Command-line interface for CodeGuard AI planned-change impact analysis (M1).

Example:
    python -m change_planner path/to/java-repo --change "Modify the authentication logic in AuthService"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from change_planner.planner import plan_change_impact
from change_planner.repo_service import analyze_repository
from change_planner.report import plan_to_dict, render_markdown_report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m change_planner",
        description="Analyze a Java repository and produce an evidence-backed change-impact report (no LLM required).",
    )
    parser.add_argument("repo_path", type=Path, help="Path to the Java repository directory.")
    parser.add_argument("--change", required=True, help="Planned code change description.")
    parser.add_argument(
        "--target",
        action="append",
        default=None,
        help="Optional explicit qualified class name override (repeatable).",
    )
    parser.add_argument("--max-hops", type=int, default=2, help="Maximum dependency hop depth (default: 2).")
    parser.add_argument(
        "--no-inferred",
        action="store_true",
        help="Exclude inferred heuristic links from impact and test recommendations.",
    )
    parser.add_argument(
        "--format",
        choices=("markdown", "json"),
        default="markdown",
        help="Report output format (default: markdown).",
    )
    parser.add_argument("--output", type=Path, default=None, help="Optional file path to save the report.")
    args = parser.parse_args(argv)

    try:
        analysis = analyze_repository(args.repo_path)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    plan = plan_change_impact(
        analysis,
        args.change,
        target_classes=tuple(args.target) if args.target else None,
        max_hops=args.max_hops,
        include_inferred=not args.no_inferred,
    )

    if args.format == "json":
        rendered = json.dumps(plan_to_dict(plan, analysis), indent=2) + "\n"
    else:
        rendered = render_markdown_report(plan, analysis)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(f"Report saved -> {args.output}")
    else:
        print(rendered, end="")

    return 0 if plan.analysis_status == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())

