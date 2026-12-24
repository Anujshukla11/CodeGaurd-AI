"""Change-impact planning & test recommendation orchestrator (Capabilities B & C).

Reuses:
- `architecture_intelligence.impact_and_risk.{analyze_change_impact, estimate_component_risk, estimate_propagation_risk}`
- `ml.test_ranking.two_stage.{CandidateArchRecord, rank_two_stage}`
- `ml.explainability.evidence.{ExplanationRecord, explain_ranking_decision}`

Strictly separates:
1. Direct syntax dependencies (`syntax_direct`)
2. Inferred heuristic relationships (`inferred_heuristic`)
3. Historical Git co-change evidence (`historical_cochange`)
"""

from __future__ import annotations

from dataclasses import dataclass

from architecture_intelligence.impact_and_risk import (
    ComponentRisk,
    PropagationRisk,
    analyze_change_impact,
    estimate_component_risk,
    estimate_propagation_risk,
)
from change_planner.matcher import MatchResult, match_planned_change
from change_planner.repo_service import RepositoryAnalysis
from ml.explainability.evidence import ExplanationRecord, explain_ranking_decision
from ml.test_ranking.two_stage import CandidateArchRecord, rank_two_stage

_REGRESSION_CAVEAT = (
    "Passing recommended tests reduces risk on statically mapped components, "
    "but does NOT guarantee the absence of regressions. Static analysis cannot capture "
    "reflection, dependency-injection wiring, runtime configuration, or dynamic dispatch."
)


@dataclass(frozen=True)
class TargetDetail:
    """One directly targeted class with its baseline structural risk signals."""

    qualified_name: str
    simple_name: str
    file_path: str
    matched_methods: tuple[str, ...]
    component_risk: ComponentRisk


@dataclass(frozen=True)
class ImpactedItem:
    """One downstream affected production class with traceable dependency path."""

    qualified_name: str
    simple_name: str
    file_path: str
    distance: int
    impact_tier: str
    weakest_provenance: str  # "syntax_direct" | "inferred_heuristic"
    path: tuple[str, ...]
    path_edge_types: tuple[tuple[str, ...], ...]
    path_provenances: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class CoChangeItem:
    """Historical Git co-change coupling kept separate from structural dependencies."""

    qualified_name: str
    simple_name: str
    file_path: str
    related_changed_class: str
    co_change_count: int
    jaccard: float
    note: str = "Historical co-change only — does NOT prove a direct code dependency."


@dataclass(frozen=True)
class TestRecommendation:
    """Ranked test recommendation with provenance, evidence, and missing-input disclosures."""

    __test__ = False

    rank: int
    test_name: str
    file_path: str
    tier_label: str
    provenance: str  # "syntax_direct" | "inferred_heuristic" | "mirror_fallback"
    distance: int | None
    dependency_path: tuple[str, ...]
    reason: str
    missing_inputs: tuple[str, ...]
    explanation: ExplanationRecord


@dataclass(frozen=True)
class ChangeImpactPlan:
    """Consolidated evidence-backed impact and test-recommendation plan."""

    analysis_status: str  # "complete" | "needs_clarification" | "unresolved_targets"
    query: str
    max_hops: int
    include_inferred: bool
    match_result: MatchResult
    target_source: str  # "matcher" | "explicit_override"
    direct_targets: tuple[TargetDetail, ...]
    unresolved_targets: tuple[str, ...]
    syntax_direct_impacts: tuple[ImpactedItem, ...]
    inferred_heuristic_impacts: tuple[ImpactedItem, ...]
    historical_co_change: tuple[CoChangeItem, ...]
    affected_packages: tuple[str, ...]
    impacted_method_keys: tuple[str, ...]
    propagation_risk: PropagationRisk | None
    recommended_tests: tuple[TestRecommendation, ...]
    total_test_classes: int
    unreached_tests_count: int
    test_mapping_notes: tuple[str, ...]
    limitations: tuple[str, ...]
    clarification_message: str | None


def _simple(qname: str) -> str:
    return qname.rsplit(".", 1)[-1]


def _format_path_reason(item_path: tuple[str, ...], edge_types: tuple[tuple[str, ...], ...], prov: str) -> str:
    if len(item_path) < 2:
        return "Directly targeted class"
    segments: list[str] = []
    for i in range(len(item_path) - 1):
        etypes = "/".join(edge_types[i]) if i < len(edge_types) and edge_types[i] else "depends_on"
        segments.append(f"{_simple(item_path[i])} <-[{etypes}]- {_simple(item_path[i + 1])}")
    prefix = "Direct syntax dependency" if prov == "syntax_direct" else "Inferred heuristic link (verify manually)"
    return f"{prefix}: " + " ; ".join(segments)


def _is_mirror_test_class(test_qname: str, target_classes: set[str]) -> bool:
    t_simple = _simple(test_qname)
    for tc in target_classes:
        s = _simple(tc)
        if t_simple in (f"{s}Test", f"Test{s}", f"{s}Tests", f"{s}IT"):
            return True
    return False


def _direct_method_hits(
    analysis: RepositoryAnalysis,
    target_methods: tuple[str, ...],
) -> tuple[set[str], set[str]]:
    """Return `(syntax_hit_test_classes, any_hit_test_classes)` calling targeted methods."""
    mcg = analysis.arch_graph.method_call_graph
    seeds: list[str] = []
    for tm in target_methods:
        if tm in mcg:
            seeds.append(tm)
        elif "(" not in tm:
            pref = f"{tm}("
            seeds.extend(k for k in mcg.nodes() if k.startswith(pref))
    syntax_tests: set[str] = set()
    all_tests: set[str] = set()
    cg = analysis.arch_graph.class_graph
    for seed in seeds:
        for caller in mcg.predecessors(seed):
            cls_qname = str(mcg.nodes[caller].get("class_qname", ""))
            if not cls_qname or not cg.has_node(cls_qname) or not cg.nodes[cls_qname].get("is_test_class"):
                continue
            all_tests.add(cls_qname)
            if str(mcg[caller][seed].get("provenance", "syntax_direct")) == "syntax_direct":
                syntax_tests.add(cls_qname)
    return syntax_tests, all_tests


def _build_limitations(analysis: RepositoryAnalysis, include_inferred: bool) -> tuple[str, ...]:
    notes = [_REGRESSION_CAVEAT]
    if not analysis.is_git_repo:
        notes.append("Not a Git repository: historical co-change evidence could not be mined.")
    if analysis.parse_error_files:
        notes.append(
            f"{len(analysis.parse_error_files)} Java file(s) had parse errors; dependencies from those files may be incomplete."
        )
    if include_inferred:
        notes.append(
            "Inferred heuristic links are shown in a separate section and should be manually verified before editing."
        )
    notes.append(
        "Execution duration, runtime JaCoCo coverage, and historical test flakiness logs are not executed in static mode."
    )
    return tuple(notes)


def plan_change_impact(
    analysis: RepositoryAnalysis,
    query: str,
    *,
    target_classes: tuple[str, ...] | list[str] | None = None,
    target_methods: tuple[str, ...] | list[str] | None = None,
    max_hops: int = 2,
    include_inferred: bool = True,
    min_confidence: float = 0.60,
    ambiguity_margin: float = 0.12,
) -> ChangeImpactPlan:
    """Analyze a planned change against `analysis` and return an evidence-backed plan."""
    if max_hops < 0:
        raise ValueError(f"max_hops must be >= 0, got {max_hops}")

    match_res = match_planned_change(
        analysis,
        query,
        min_confidence=min_confidence,
        ambiguity_margin=ambiguity_margin,
    )
    limitations = _build_limitations(analysis, include_inferred=include_inferred)
    total_tests = sum(
        1 for _, nd in analysis.arch_graph.class_graph.nodes(data=True) if nd.get("is_test_class")
    )

    if target_classes:
        chosen_classes = tuple(sorted(set(target_classes)))
        chosen_methods = tuple(sorted(set(target_methods or ())))
        target_source = "explicit_override"
    else:
        if match_res.is_ambiguous:
            return ChangeImpactPlan(
                analysis_status="needs_clarification",
                query=query,
                max_hops=max_hops,
                include_inferred=include_inferred,
                match_result=match_res,
                target_source="matcher",
                direct_targets=(),
                unresolved_targets=(),
                syntax_direct_impacts=(),
                inferred_heuristic_impacts=(),
                historical_co_change=(),
                affected_packages=(),
                impacted_method_keys=(),
                propagation_risk=None,
                recommended_tests=(),
                total_test_classes=total_tests,
                unreached_tests_count=total_tests,
                test_mapping_notes=("Target class must be clarified before recommending tests.",),
                limitations=limitations,
                clarification_message=match_res.clarification_message,
            )
        chosen_classes = match_res.selected_classes
        chosen_methods = match_res.selected_methods
        target_source = "matcher"

    # Run twice strictly to keep syntax-only distances separate from inferred distances
    impact_syntax = analyze_change_impact(
        arch_graph=analysis.arch_graph,
        changed_classes=chosen_classes,
        changed_methods=chosen_methods,
        max_hops=max_hops,
        include_inferred=False,
        include_wildcard=False,
        include_co_change=True,
    )
    impact_all = analyze_change_impact(
        arch_graph=analysis.arch_graph,
        changed_classes=chosen_classes,
        changed_methods=chosen_methods,
        max_hops=max_hops,
        include_inferred=include_inferred,
        include_wildcard=False,
        include_co_change=True,
    )

    resolved_classes = [c for c in chosen_classes if c not in impact_all.unresolved_changed_classes]
    if not resolved_classes:
        return ChangeImpactPlan(
            analysis_status="unresolved_targets",
            query=query,
            max_hops=max_hops,
            include_inferred=include_inferred,
            match_result=match_res,
            target_source=target_source,
            direct_targets=(),
            unresolved_targets=impact_all.unresolved_changed_classes,
            syntax_direct_impacts=(),
            inferred_heuristic_impacts=(),
            historical_co_change=(),
            affected_packages=(),
            impacted_method_keys=(),
            propagation_risk=None,
            recommended_tests=(),
            total_test_classes=total_tests,
            unreached_tests_count=total_tests,
            test_mapping_notes=("None of the requested target classes exist in the analyzed repository.",),
            limitations=limitations,
            clarification_message=(
                f"Target class(es) not found in repository: {', '.join(impact_all.unresolved_changed_classes)}"
            ),
        )

    direct_targets = tuple(
        TargetDetail(
            qualified_name=cls_q,
            simple_name=_simple(cls_q),
            file_path=analysis.class_to_file.get(cls_q, "<unknown>"),
            matched_methods=tuple(m for m in chosen_methods if m.startswith(f"{cls_q}.")),
            component_risk=estimate_component_risk(analysis.component_metrics[cls_q]),
        )
        for cls_q in resolved_classes
        if cls_q in analysis.component_metrics
    )

    syntax_items: list[ImpactedItem] = []
    inferred_items: list[ImpactedItem] = []
    affected_pkgs: set[str] = set()
    impacted_prod_set: set[str] = set(resolved_classes)

    for cls_q in resolved_classes:
        if cls_q in analysis.component_metrics:
            affected_pkgs.add(analysis.component_metrics[cls_q].package)

    for qname, node in sorted(
        impact_all.impacted_nodes.items(),
        key=lambda kv: (kv[1].distance, kv[1].weakest_provenance != "syntax_direct", kv[0]),
    ):
        if node.is_test_class or node.distance == 0:
            continue
        impacted_prod_set.add(qname)
        if qname in analysis.component_metrics:
            affected_pkgs.add(analysis.component_metrics[qname].package)
        item = ImpactedItem(
            qualified_name=qname,
            simple_name=_simple(qname),
            file_path=analysis.class_to_file.get(qname, "<unknown>"),
            distance=node.distance,
            impact_tier=node.impact_tier,
            weakest_provenance=node.weakest_provenance,
            path=node.path,
            path_edge_types=node.path_edge_types,
            path_provenances=node.path_provenances,
            reason=_format_path_reason(node.path, node.path_edge_types, node.weakest_provenance),
        )
        if node.weakest_provenance == "syntax_direct":
            syntax_items.append(item)
        else:
            inferred_items.append(item)

    co_change_items = tuple(
        CoChangeItem(
            qualified_name=c.qualified_name,
            simple_name=_simple(c.qualified_name),
            file_path=analysis.class_to_file.get(c.qualified_name, "<unknown>"),
            related_changed_class=c.related_changed_class,
            co_change_count=c.co_change_count,
            jaccard=c.jaccard,
        )
        for c in impact_all.co_change_candidates
    )

    # Keep structural propagation risk strictly free of historical co-change
    prop_risk = estimate_propagation_risk(
        impact_all,
        analysis.component_metrics,
        include_co_change_signal=False,
    )

    # Build static test recommendation candidates (strictly reusing `rank_two_stage`!)
    test_to_covered_prod: dict[str, set[str]] = {}
    for t_cls, p_cls, prov in analysis.arch_graph.test_to_prod_edges:
        if p_cls in impacted_prod_set and (include_inferred or prov == "syntax_direct"):
            test_to_covered_prod.setdefault(t_cls, set()).add(p_cls)

    syntax_m_hits, all_m_hits = _direct_method_hits(analysis, chosen_methods)
    target_set = set(resolved_classes)
    test_names = sorted(
        q for q, nd in analysis.arch_graph.class_graph.nodes(data=True) if nd.get("is_test_class")
    )

    candidates: list[CandidateArchRecord] = []
    for tname in test_names:
        node_all = impact_all.impacted_nodes.get(tname)
        node_syn = impact_syntax.impacted_nodes.get(tname)
        dist_all = node_all.distance if node_all is not None else -1
        dist_syn = node_syn.distance if node_syn is not None else -1
        weak_prov = node_all.weakest_provenance if node_all is not None else "none"
        is_mirror = _is_mirror_test_class(tname, target_set)
        rel_proxy = 0.0
        if dist_syn == 1 or tname in syntax_m_hits:
            rel_proxy = 1.0
        elif 1 < dist_syn <= max_hops:
            rel_proxy = round(1.0 / dist_syn, 3)
        elif dist_all >= 1 or tname in all_m_hits:
            rel_proxy = round(0.6 / max(dist_all, 1), 3)
        elif is_mirror:
            rel_proxy = 0.4

        candidates.append(
            CandidateArchRecord(
                test_name=tname,
                duration_seconds=1.0,  # Uniform placeholder (no runtime Surefire timings executed)
                static_relevance=rel_proxy,
                dist_all=dist_all,
                dist_syntax_only=dist_syn,
                weakest_provenance=weak_prov,
                direct_method_call_hit=(tname in all_m_hits),
                direct_method_syntax_hit=(tname in syntax_m_hits),
                is_mirror_test=is_mirror,
                co_change_count=0,
                co_change_jaccard=0.0,
                is_d4j_relevant=False,
                covered_impacted_prod=frozenset(test_to_covered_prod.get(tname, ())),
            )
        )

    ranked = rank_two_stage(
        candidates,
        max_hops=max_hops,
        include_inferred=include_inferred,
        include_co_change=False,  # Historical co-change remains strictly separate
        coverage_mode="none",
        stage2_mode="ordinary",
        tie_break="duration",
    )
    cand_by_name = {c.test_name: c for c in candidates}
    missing_test_inputs = ("execution_duration", "reliability_history", "runtime_coverage")
    cg = analysis.arch_graph.class_graph
    impacted_prod_packages = {
        analysis.component_metrics[q].package
        for q in impacted_prod_set
        if q in analysis.component_metrics
    }

    # Build static tie-break metadata strictly inside equal `(tier, effective_dist)` groups
    # without modifying `ml/test_ranking/two_stage.py` (preserves research reproducibility).
    def _has_direct_test_annotation(test_qname: str) -> bool:
        for prod_q in impacted_prod_set:
            if not cg.has_edge(test_qname, prod_q):
                continue
            edata = cg[test_qname][prod_q]
            if (
                str(edata.get("provenance", "")) == "syntax_direct"
                and "test_annotation" in edata.get("edge_types", ())
            ):
                return True
        return False

    non_fallback_entries: list[tuple[object, bool, bool, bool]] = []
    unreached_count = 0
    for dec in ranked:
        if dec.tier_label == "unreached_fallback":
            unreached_count += 1
            continue
        has_ann = _has_direct_test_annotation(dec.test_name)
        is_impacted_mirror = _is_mirror_test_class(dec.test_name, impacted_prod_set)
        test_pkg = (
            analysis.component_metrics[dec.test_name].package
            if dec.test_name in analysis.component_metrics
            else ""
        )
        same_pkg = bool(test_pkg and test_pkg in impacted_prod_packages)
        non_fallback_entries.append((dec, has_ann, is_impacted_mirror, same_pkg))

    # Strict revised order within equal `(tier, effective_dist)` ONLY:
    # 1. Direct `test_annotation` link to an impacted prod class
    # 2. Mirrors an impacted prod class (no separate direct-target mirror priority)
    # 3. Same package as an impacted prod class
    # 4. Case-insensitive class name (qualified lowercase fallback for collisions)
    non_fallback_entries.sort(
        key=lambda item: (
            item[0].tier,
            item[0].effective_dist,
            0 if item[1] else 1,
            0 if item[2] else 1,
            0 if item[3] else 1,
            _simple(item[0].test_name).lower(),
            item[0].test_name.lower(),
        )
    )

    tie_group_counts: dict[tuple[str, int], int] = {}
    for dec, _, _, _ in non_fallback_entries:
        gkey = (dec.tier_label, dec.effective_dist)
        tie_group_counts[gkey] = tie_group_counts.get(gkey, 0) + 1
    has_static_tie = any(cnt >= 2 for cnt in tie_group_counts.values())

    recommendations: list[TestRecommendation] = []
    for dec, has_ann, is_impacted_mirror, same_pkg in non_fallback_entries:
        node_all = impact_all.impacted_nodes.get(dec.test_name)
        node_syn = impact_syntax.impacted_nodes.get(dec.test_name)
        cand = cand_by_name[dec.test_name]
        evidence_node = node_all
        if dec.tier_label in ("direct_syntax_or_self", "syntax_impact"):
            prov = "syntax_direct"
            # Always trace syntax_direct recommendations on the syntax-only graph
            # so an inferred shortcut path is never mislabeled as a direct syntax edge.
            evidence_node = node_syn if node_syn is not None else node_all
            if evidence_node is not None and len(evidence_node.path) >= 2:
                reason = _format_path_reason(
                    evidence_node.path,
                    evidence_node.path_edge_types,
                    "syntax_direct",
                )
            elif cand.direct_method_syntax_hit:
                reason = "Direct syntax_direct call to a matched target method."
            else:
                reason = "Directly references the targeted class."
        elif dec.tier_label == "inferred_impact":
            prov = "inferred_heuristic"
            if node_all is not None and len(node_all.path) >= 2:
                reason = _format_path_reason(node_all.path, node_all.path_edge_types, "inferred_heuristic")
            else:
                reason = "Inferred heuristic call relationship to a targeted method (verify manually)."
        else:
            prov = "mirror_fallback"
            reason = "Naming-convention mirror test (no static dependency edge verified — confirm manually)."

        rank_num = len(recommendations) + 1
        tie_group_size = tie_group_counts[(dec.tier_label, dec.effective_dist)]
        basis: list[str] = []
        if has_ann:
            basis.append("test_annotation_link")
        if is_impacted_mirror:
            basis.append("mirrors_impacted_prod")
        if same_pkg:
            basis.append("same_package_as_impacted_prod")
        if not basis:
            basis.append("case_insensitive_class_name" if tie_group_size >= 2 else "not_tied")

        expl = explain_ranking_decision(
            test_name=dec.test_name,
            rank=rank_num,
            tier_label=dec.tier_label,
            relevance_score=cand.static_relevance,
            provenance=prov,
            duration_seconds=0.0,
            reliability=None,
            missing_inputs=missing_test_inputs,
        )
        expl.signal_breakdown["tie_group_size"] = tie_group_size
        expl.signal_breakdown["tie_break_basis"] = basis
        recommendations.append(
            TestRecommendation(
                rank=rank_num,
                test_name=dec.test_name,
                file_path=analysis.class_to_file.get(dec.test_name, "<unknown>"),
                tier_label=dec.tier_label,
                provenance=prov,
                distance=(evidence_node.distance if evidence_node is not None else None),
                dependency_path=(evidence_node.path if evidence_node is not None else ()),
                reason=reason,
                missing_inputs=missing_test_inputs,
                explanation=expl,
            )
        )

    mapping_notes: list[str] = []
    if total_tests == 0:
        mapping_notes.append(
            "No JUnit test classes were detected in this repository; static test recommendations are unavailable."
        )
    elif not recommendations:
        mapping_notes.append(
            f"None of the {total_tests} discovered test class(es) could be mapped to the target change "
            f"within max_hops={max_hops} or by naming convention."
        )
    else:
        if has_static_tie:
            mapping_notes.append(
                "Tests tied on static tier and hop distance are ordered deterministically "
                "(direct test_annotation link, impacted-class mirror, same package, case-insensitive class name); "
                "this ordering is NOT a measured probability of catching bugs."
            )
        if any(r.provenance == "mirror_fallback" for r in recommendations):
            mapping_notes.append(
                "Some recommendations rely on naming-convention mirror fallback because no static edge was found."
            )
        if unreached_count > 0:
            mapping_notes.append(
                f"{unreached_count} other test class(es) had no static or naming link to this change within max_hops={max_hops}."
            )
    mapping_notes.append(
        "Execution durations, historical flakiness, and runtime coverage are unavailable in static analysis mode."
    )

    return ChangeImpactPlan(
        analysis_status="complete",
        query=query,
        max_hops=max_hops,
        include_inferred=include_inferred,
        match_result=match_res,
        target_source=target_source,
        direct_targets=direct_targets,
        unresolved_targets=impact_all.unresolved_changed_classes,
        syntax_direct_impacts=tuple(syntax_items),
        inferred_heuristic_impacts=tuple(inferred_items),
        historical_co_change=co_change_items,
        affected_packages=tuple(sorted(affected_pkgs)),
        impacted_method_keys=impact_all.impacted_method_keys,
        propagation_risk=prop_risk,
        recommended_tests=tuple(recommendations),
        total_test_classes=total_tests,
        unreached_tests_count=unreached_count,
        test_mapping_notes=tuple(mapping_notes),
        limitations=limitations,
        clarification_message=None,
    )

