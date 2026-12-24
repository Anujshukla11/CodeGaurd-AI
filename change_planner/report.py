"""Consolidated JSON and Markdown report formatters for `ChangeImpactPlan`."""

from __future__ import annotations

from dataclasses import asdict

from change_planner.planner import ChangeImpactPlan
from change_planner.repo_service import RepositoryAnalysis


def plan_to_dict(plan: ChangeImpactPlan, analysis: RepositoryAnalysis | None = None) -> dict[str, object]:
    """Convert a `ChangeImpactPlan` (and optional repository summary) to plain JSON-safe dicts."""
    payload: dict[str, object] = {
        "analysis_status": plan.analysis_status,
        "query": plan.query,
        "target_source": plan.target_source,
        "max_hops": plan.max_hops,
        "include_inferred": plan.include_inferred,
        "clarification_message": plan.clarification_message,
        "match_result": asdict(plan.match_result),
        "direct_targets": [asdict(t) for t in plan.direct_targets],
        "unresolved_targets": list(plan.unresolved_targets),
        "syntax_direct_impacts": [asdict(i) for i in plan.syntax_direct_impacts],
        "inferred_heuristic_impacts": [asdict(i) for i in plan.inferred_heuristic_impacts],
        "historical_co_change": [asdict(c) for c in plan.historical_co_change],
        "affected_packages": list(plan.affected_packages),
        "impacted_method_keys": list(plan.impacted_method_keys),
        "propagation_risk": asdict(plan.propagation_risk) if plan.propagation_risk is not None else None,
        "recommended_tests": [asdict(t) for t in plan.recommended_tests],
        "total_test_classes": plan.total_test_classes,
        "unreached_tests_count": plan.unreached_tests_count,
        "test_mapping_notes": list(plan.test_mapping_notes),
        "limitations": list(plan.limitations),
    }
    if analysis is not None:
        payload["repository"] = {
            "repo_name": analysis.repo_name,
            "repo_path": analysis.repo_path,
            "is_git_repo": analysis.is_git_repo,
            "java_files_found": analysis.java_files_found,
            "summary": dict(analysis.summary),
            "warnings": list(analysis.warnings),
            "parse_error_files": list(analysis.parse_error_files),
            "unreadable_files": list(analysis.unreadable_files),
        }
    return payload


def render_markdown_report(plan: ChangeImpactPlan, analysis: RepositoryAnalysis) -> str:
    """Render an accessible, evidence-separated Markdown analysis report."""
    s = analysis.summary
    lines: list[str] = [
        f"# CodeGuard AI — Change-Impact Report: `{analysis.repo_name}`",
        "",
        f"- **Planned change:** {plan.query}",
        f"- **Status:** `{plan.analysis_status}` (`target_source={plan.target_source}`, `max_hops={plan.max_hops}`, `include_inferred={plan.include_inferred}`)",
        f"- **Repository:** `{analysis.repo_path}` (`git={analysis.is_git_repo}`)",
        (
            f"- **Static summary:** `{s.get('java_files_parsed', 0)}` Java files, "
            f"`{s.get('num_prod_classes', 0)}` production classes, "
            f"`{s.get('num_test_classes', 0)}` test classes, "
            f"`{s.get('num_class_edges', 0)}` class edges, "
            f"`{s.get('num_co_change_edges', 0)}` historical co-change edges"
        ),
        "",
    ]

    if analysis.warnings:
        lines.append("## Repository Warnings")
        lines.extend(f"- {w}" for w in analysis.warnings)
        lines.append("")

    lines.append("## Target Matching")
    lines.append(f"- **Match status:** `{plan.match_result.status}` (`is_ambiguous={plan.match_result.is_ambiguous}`)")
    if plan.clarification_message:
        lines.append(f"- **Clarification needed:** {plan.clarification_message}")
    if plan.match_result.candidates:
        lines.append("")
        lines.append("| Rank | Class | File | Score | Confidence | Evidence |")
        lines.append("|---:|---|---|---:|---|---|")
        for idx, c in enumerate(plan.match_result.candidates, start=1):
            ev = "; ".join(c.reasons) or "Token match"
            role = " *(test)*" if c.is_test_class else ""
            lines.append(f"| {idx} | `{c.qualified_name}`{role} | `{c.file_path}` | {c.score:.2f} | `{c.confidence}` | {ev} |")
    lines.append("")

    if plan.analysis_status != "complete":
        lines.append("## Next Step")
        lines.append("Re-run with a more specific class/method name or pass `--target <qualified.ClassName>`.")
        lines.append("")
        lines.append("## Limitations")
        lines.extend(f"- {lim}" for lim in plan.limitations)
        return "\n".join(lines) + "\n"

    lines.append("## 1. Directly Targeted Components")
    for t in plan.direct_targets:
        methods_note = f" — matched methods: {', '.join(f'`{m}`' for m in t.matched_methods)}" if t.matched_methods else ""
        lines.append(
            f"- **`{t.qualified_name}`** (`{t.file_path}`){methods_note}  \n"
            f"  Baseline structural risk proxy: `{t.component_risk.score:.2f}` "
            f"(missing: {', '.join(t.component_risk.missing_inputs) or 'none'})"
        )
        if t.component_risk.evidence_reasons:
            lines.append("  - Signals: " + "; ".join(t.component_risk.evidence_reasons))
    lines.append("")

    lines.append("## 2. Direct Syntax Dependencies (`syntax_direct`)")
    if plan.syntax_direct_impacts:
        lines.append("| Class | File | Hop | Tier | Evidence Path |")
        lines.append("|---|---|---:|---|---|")
        for item in plan.syntax_direct_impacts:
            lines.append(
                f"| `{item.qualified_name}` | `{item.file_path}` | {item.distance} | `{item.impact_tier}` | {item.reason} |"
            )
    else:
        lines.append("- None found within the configured hop limit.")
    lines.append("")

    lines.append("## 3. Inferred Heuristic Relationships (`inferred_heuristic` — Verify Manually)")
    if plan.inferred_heuristic_impacts:
        lines.append("| Class | File | Hop | Tier | Evidence Path |")
        lines.append("|---|---|---:|---|---|")
        for item in plan.inferred_heuristic_impacts:
            lines.append(
                f"| `{item.qualified_name}` | `{item.file_path}` | {item.distance} | `{item.impact_tier}` | {item.reason} |"
            )
    else:
        lines.append("- None found (or inferred links disabled).")
    lines.append("")

    lines.append("## 4. Historical Git Co-Change Evidence (`historical_cochange` — Separate From Dependencies)")
    if plan.historical_co_change:
        lines.append("| Class | File | Related Target | Co-Changes | Jaccard | Note |")
        lines.append("|---|---|---|---:|---:|---|")
        for cc in plan.historical_co_change:
            lines.append(
                f"| `{cc.qualified_name}` | `{cc.file_path}` | `{cc.related_changed_class}` | "
                f"{cc.co_change_count} | {cc.jaccard:.2f} | {cc.note} |"
            )
    else:
        note = "No repeated co-changes met threshold." if analysis.is_git_repo else "Unavailable (not a Git repository)."
        lines.append(f"- {note}")
    lines.append("")

    lines.append("## 5. Affected Packages & Structural Propagation Risk")
    lines.append("- **Affected packages:** " + (", ".join(f"`{p or '<default>'}`" for p in plan.affected_packages) or "none"))
    if plan.propagation_risk is not None:
        lines.append(f"- **Structural propagation risk proxy:** `{plan.propagation_risk.score:.2f}` *(excludes historical co-change)*")
        lines.extend(f"  - {r}" for r in plan.propagation_risk.evidence_reasons)
    lines.append("")

    lines.append("## 6. Recommended Tests")
    if plan.recommended_tests:
        lines.append("| Rank | Test Class | File | Tier | Provenance | Reason |")
        lines.append("|---:|---|---|---|---|---|")
        for tr in plan.recommended_tests:
            lines.append(
                f"| {tr.rank} | `{tr.test_name}` | `{tr.file_path}` | `{tr.tier_label}` | `{tr.provenance}` | {tr.reason} |"
            )
    else:
        lines.append("- No relevant test classes could be mapped automatically.")
    if plan.test_mapping_notes:
        lines.append("")
        lines.extend(f"- {n}" for n in plan.test_mapping_notes)
    lines.append("")

    lines.append("## 7. Limitations & Uncertainty")
    lines.extend(f"- {lim}" for lim in plan.limitations)
    return "\n".join(lines) + "\n"

