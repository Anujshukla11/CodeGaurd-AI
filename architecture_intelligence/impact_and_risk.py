"""Provenance-aware change-impact analysis and 3 distinct risk assessments (`D-010`).

Architectural rule: `ComponentRisk`, `ChangeRisk`, and `PropagationRisk` represent
different questions and are intentionally NEVER collapsed into a single opaque score:
- `ComponentRisk`: baseline structural/historical risk of a component in general.
- `ChangeRisk`: risk introduced by a specific code modification.
- `PropagationRisk`: risk that this modification ripples to other components.

Historical co-change candidates are reported separately from structural impact
paths and never mixed into `impacted_nodes` or `stage1_candidate_tests`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import heapq
import math

from architecture_intelligence.graph_builder import ArchitectureGraph
from architecture_intelligence.graph_metrics import ComponentMetrics
from repository_analyzer.dependency_graph import _PROVENANCE_RANK

_IMPACT_TIER_BY_DIST = {
    0: "direct_change",
    1: "direct_dependent",
}


@dataclass(frozen=True)
class ImpactNode:
    """Single class reachable from changed classes along reverse dependency edges."""

    qualified_name: str
    distance: int
    impact_tier: str  # "direct_change", "direct_dependent", "indirect_dependent"
    is_test_class: bool
    path: tuple[str, ...]
    path_edge_types: tuple[tuple[str, ...], ...]
    path_provenances: tuple[str, ...]
    weakest_provenance: str


@dataclass(frozen=True)
class CoChangeCandidate:
    """Historical co-change coupling signal kept separate from structural impact."""

    qualified_name: str
    related_changed_class: str
    co_change_count: int
    jaccard: float
    provenance: str = "historical_cochange"


@dataclass(frozen=True)
class ImpactReport:
    """Configurable-hop change-impact report supporting Stage-1 test selection & planning."""

    changed_classes: tuple[str, ...]
    changed_methods: tuple[str, ...]
    max_hops: int
    include_inferred: bool
    include_wildcard: bool
    impacted_nodes: dict[str, ImpactNode]
    impacted_method_keys: tuple[str, ...]
    co_change_candidates: tuple[CoChangeCandidate, ...]
    stage1_candidate_tests: tuple[str, ...]
    unresolved_changed_classes: tuple[str, ...]


@dataclass(frozen=True)
class ComponentRisk:
    """Baseline risk of a component independent of any specific edit."""

    qualified_name: str
    score: float
    signals: dict[str, float]
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]


@dataclass(frozen=True)
class ChangeRisk:
    """Risk associated with a specific proposed or actual code modification."""

    score: float
    signals: dict[str, float]
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    source: str  # "heuristic_signals" or "external_model_probability"


@dataclass(frozen=True)
class PropagationRisk:
    """Risk that a modification propagates to dependent production components."""

    score: float
    signals: dict[str, float]
    evidence_reasons: tuple[str, ...]
    missing_inputs: tuple[str, ...]


def _clamp01(value: float) -> float:
    return round(max(0.0, min(1.0, float(value))), 4)


def _match_method_seed_keys(
    method_call_graph,
    changed_methods: tuple[str, ...] | list[str],
) -> list[str]:
    """Match overload-safe `signature_key` inputs first, falling back to unoverloaded prefix."""
    seeds: set[str] = set()
    for raw in changed_methods:
        if raw in method_call_graph:
            seeds.add(raw)
        elif "(" not in raw:
            prefix = f"{raw}("
            for mkey in method_call_graph.nodes():
                if mkey.startswith(prefix):
                    seeds.add(mkey)
    return sorted(seeds)


def analyze_change_impact(
    arch_graph: ArchitectureGraph,
    changed_classes: set[str] | list[str] | tuple[str, ...],
    changed_methods: set[str] | list[str] | tuple[str, ...] = (),
    max_hops: int = 2,
    include_inferred: bool = True,
    include_wildcard: bool = False,
    include_co_change: bool = True,
    min_co_change_jaccard: float = 0.0,
) -> ImpactReport:
    """Run provenance-aware reverse-dependency impact traversal with configurable `max_hops`.

    Defaults to `max_hops=2` per `D-010` while supporting `1, 2, 3, 4` (or any `>= 0`)
    for experimental recall/noise sweeps (`EXP-P-003`). Uses priority-ordered search
    `(distance, -weakest_provenance_rank)` so equal-hop ties always keep the strongest
    provenance path deterministically.
    """
    if max_hops < 0:
        raise ValueError(f"max_hops must be >= 0, got {max_hops}")

    cg = arch_graph.class_graph
    sorted_changed = tuple(sorted(set(changed_classes)))
    sorted_methods = tuple(sorted(set(changed_methods)))
    unresolved = tuple(c for c in sorted_changed if c not in cg)

    # Heap entries: (dist, -weakest_prov_rank, node, path, edge_types_along_path, provs_along_path)
    best_key: dict[str, tuple[int, int]] = {}
    best_node: dict[str, ImpactNode] = {}
    heap: list[
        tuple[int, int, str, tuple[str, ...], tuple[tuple[str, ...], ...], tuple[str, ...]]
    ] = []

    for cls_name in sorted_changed:
        if cls_name not in cg:
            continue
        state = (0, -_PROVENANCE_RANK["syntax_direct"])
        best_key[cls_name] = state
        heapq.heappush(heap, (0, state[1], cls_name, (cls_name,), (), ()))

    while heap:
        dist, neg_prov, current, path, path_etypes, path_provs = heapq.heappop(heap)
        if best_key.get(current) != (dist, neg_prov):
            continue

        weakest_prov = (
            min(path_provs, key=lambda p: _PROVENANCE_RANK[p]) if path_provs else "syntax_direct"
        )
        best_node[current] = ImpactNode(
            qualified_name=current,
            distance=dist,
            impact_tier=_IMPACT_TIER_BY_DIST.get(dist, "indirect_dependent"),
            is_test_class=bool(cg.nodes[current].get("is_test_class")),
            path=path,
            path_edge_types=path_etypes,
            path_provenances=path_provs,
            weakest_provenance=weakest_prov,
        )

        if dist >= max_hops:
            continue
        # Separate production impact propagation from test mapping:
        # test nodes are recorded as impacted candidates, but must never act as
        # intermediate bridges introducing unrelated production (or test) classes.
        if dist > 0 and bool(cg.nodes[current].get("is_test_class")):
            continue

        for dependent in sorted(cg.predecessors(current)):
            edata = cg[dependent][current]
            prov = str(edata.get("provenance", "syntax_direct"))
            if prov == "package_wildcard" and not include_wildcard:
                continue
            if prov == "inferred_heuristic" and not include_inferred:
                continue
            next_dist = dist + 1
            next_neg_prov = max(neg_prov, -_PROVENANCE_RANK[prov])
            next_state = (next_dist, next_neg_prov)
            prev_best = best_key.get(dependent)
            if prev_best is None or next_state < prev_best:
                best_key[dependent] = next_state
                heapq.heappush(
                    heap,
                    (
                        next_dist,
                        next_neg_prov,
                        dependent,
                        path + (dependent,),
                        path_etypes + (tuple(edata.get("edge_types", ())),),
                        path_provs + (prov,),
                    ),
                )

    # Reverse method-call propagation (configurable `max_hops`, provenance-gated)
    mcg = arch_graph.method_call_graph
    method_seeds = _match_method_seed_keys(mcg, sorted_methods)
    method_dists: dict[str, int] = {k: 0 for k in method_seeds}
    mq: deque[tuple[str, int]] = deque((k, 0) for k in method_seeds)
    while mq:
        mcur, mdist = mq.popleft()
        if mdist >= max_hops:
            continue
        mcur_cls = str(mcg.nodes[mcur].get("class_qname", ""))
        if mdist > 0 and mcur_cls and cg.has_node(mcur_cls) and bool(cg.nodes[mcur_cls].get("is_test_class")):
            continue
        for caller in sorted(mcg.predecessors(mcur)):
            if caller in method_dists:
                continue
            mprov = str(mcg[caller][mcur].get("provenance", "syntax_direct"))
            if mprov == "inferred_heuristic" and not include_inferred:
                continue
            method_dists[caller] = mdist + 1
            mq.append((caller, mdist + 1))

    # Separate historical co-change candidates (NEVER merged into impacted_nodes!)
    co_candidates: list[CoChangeCandidate] = []
    if include_co_change and arch_graph.co_change_graph.number_of_edges() > 0:
        changed_set = set(sorted_changed)
        seen_pairs: dict[str, CoChangeCandidate] = {}
        for cls_name in sorted_changed:
            if cls_name not in arch_graph.co_change_graph:
                continue
            for neighbor in sorted(arch_graph.co_change_graph.neighbors(cls_name)):
                if neighbor in changed_set:
                    continue
                edata = arch_graph.co_change_graph[cls_name][neighbor]
                jaccard = float(edata.get("jaccard", 0.0))
                if jaccard < min_co_change_jaccard:
                    continue
                cand = CoChangeCandidate(
                    qualified_name=neighbor,
                    related_changed_class=cls_name,
                    co_change_count=int(edata.get("co_change_count", 0)),
                    jaccard=jaccard,
                )
                prev = seen_pairs.get(neighbor)
                if prev is None or (cand.jaccard, cand.co_change_count) > (
                    prev.jaccard,
                    prev.co_change_count,
                ):
                    seen_pairs[neighbor] = cand
        co_candidates = sorted(
            seen_pairs.values(),
            key=lambda c: (-c.jaccard, -c.co_change_count, c.qualified_name),
        )

    stage1_tests = tuple(
        node.qualified_name
        for node in sorted(
            (n for n in best_node.values() if n.is_test_class),
            key=lambda n: (n.distance, -_PROVENANCE_RANK[n.weakest_provenance], n.qualified_name),
        )
    )

    return ImpactReport(
        changed_classes=sorted_changed,
        changed_methods=sorted_methods,
        max_hops=max_hops,
        include_inferred=include_inferred,
        include_wildcard=include_wildcard,
        impacted_nodes=best_node,
        impacted_method_keys=tuple(sorted(method_dists)),
        co_change_candidates=tuple(co_candidates),
        stage1_candidate_tests=stage1_tests,
        unresolved_changed_classes=unresolved,
    )


def estimate_component_risk(
    metrics: ComponentMetrics,
    historical_defect_rate: float | None = None,
    historical_churn_norm: float | None = None,
    line_coverage: float | None = None,
) -> ComponentRisk:
    """Estimate baseline structural/historical risk of one component (NOT an edit).

    Re-weights only the signals actually supplied and explicitly lists `missing_inputs`
    rather than imputing fake zeros for unobserved defect history or coverage.
    """
    reasons: list[str] = []
    missing: list[str] = []
    weighted_terms: list[tuple[str, float, float]] = []

    coupling_sig = _clamp01(math.log1p(metrics.afferent_coupling + metrics.efferent_coupling) / math.log1p(20))
    weighted_terms.append(("coupling_norm", coupling_sig, 0.25))
    if metrics.afferent_coupling + metrics.efferent_coupling > 0:
        reasons.append(
            f"Structural coupling Ca={metrics.afferent_coupling}, Ce={metrics.efferent_coupling}"
        )

    complexity_sig = _clamp01(math.log1p(max(metrics.max_complexity - 1, 0)) / math.log1p(15))
    weighted_terms.append(("max_complexity_norm", complexity_sig, 0.20))
    if metrics.max_complexity > 1:
        reasons.append(f"Max method cyclomatic complexity proxy={metrics.max_complexity}")

    if metrics.call_cohesion_proxy is not None:
        low_cohesion_sig = _clamp01(1.0 - metrics.call_cohesion_proxy)
        weighted_terms.append(("low_call_cohesion_proxy", low_cohesion_sig, 0.15))
        if low_cohesion_sig >= 0.5:
            reasons.append(
                f"Low internal method-call cohesion proxy={metrics.call_cohesion_proxy:.2f} (not LCOM4)"
            )
    else:
        missing.append("call_cohesion_proxy")

    if line_coverage is not None:
        cov_gap = _clamp01(1.0 - _clamp01(line_coverage))
        weighted_terms.append(("coverage_gap", cov_gap, 0.15))
        reasons.append(f"Observed line coverage={line_coverage:.2f}")
    else:
        missing.append("line_coverage")
        test_gap = 0.0 if metrics.has_direct_test_link else 0.7
        weighted_terms.append(("no_direct_test_link_proxy", test_gap, 0.10))
        if not metrics.has_direct_test_link and not metrics.is_test_class:
            reasons.append("No syntax_direct test link detected in static graph")

    if historical_defect_rate is not None:
        def_sig = _clamp01(historical_defect_rate)
        weighted_terms.append(("historical_defect_rate", def_sig, 0.20))
        reasons.append(f"Historical past-only defect rate={def_sig:.2f}")
    else:
        missing.append("historical_defect_rate")

    if historical_churn_norm is not None:
        churn_sig = _clamp01(historical_churn_norm)
        weighted_terms.append(("historical_churn_norm", churn_sig, 0.10))
        reasons.append(f"Historical past-only churn signal={churn_sig:.2f}")
    else:
        missing.append("historical_churn_norm")

    total_w = sum(w for _, _, w in weighted_terms)
    score = _clamp01(sum(val * w for _, val, w in weighted_terms) / total_w) if total_w > 0 else 0.0
    signals = {name: val for name, val, _ in weighted_terms}

    return ComponentRisk(
        qualified_name=metrics.qualified_name,
        score=score,
        signals=signals,
        evidence_reasons=tuple(reasons),
        missing_inputs=tuple(missing),
    )


def estimate_change_risk(
    lines_added: int = 0,
    lines_deleted: int = 0,
    touched_methods_count: int = 0,
    max_touched_complexity: int = 1,
    touched_contract_surface: bool = False,
    external_model_prob: float | None = None,
) -> ChangeRisk:
    """Estimate risk of one specific edit without folding in component or propagation risk."""
    reasons: list[str] = []
    missing: list[str] = []

    churn = max(lines_added, 0) + max(lines_deleted, 0)
    churn_sig = _clamp01(math.log1p(churn) / math.log1p(300))
    method_sig = _clamp01(math.log1p(max(touched_methods_count, 0)) / math.log1p(10))
    cc_sig = _clamp01(math.log1p(max(max_touched_complexity - 1, 0)) / math.log1p(15))
    contract_sig = 1.0 if touched_contract_surface else 0.0

    signals = {
        "churn_norm": churn_sig,
        "touched_methods_norm": method_sig,
        "max_touched_complexity_norm": cc_sig,
        "touched_contract_surface": contract_sig,
    }

    if churn > 0:
        reasons.append(f"Diff churn={churn} lines (+{max(lines_added,0)}/-{max(lines_deleted,0)})")
    if touched_methods_count > 0:
        reasons.append(f"Modified/added/deleted methods={touched_methods_count}")
    if max_touched_complexity > 1:
        reasons.append(f"Max touched method complexity proxy={max_touched_complexity}")
    if touched_contract_surface:
        reasons.append("Edit touches interface/contract or overridden method surface")

    if external_model_prob is not None:
        prob = _clamp01(external_model_prob)
        signals["external_model_prob"] = prob
        reasons.append(f"Calibrated/external R(c) probability={prob:.3f}")
        return ChangeRisk(
            score=prob,
            signals=signals,
            evidence_reasons=tuple(reasons),
            missing_inputs=(),
            source="external_model_probability",
        )

    missing.append("external_model_prob")
    score = _clamp01(0.45 * churn_sig + 0.25 * method_sig + 0.20 * cc_sig + 0.10 * contract_sig)
    return ChangeRisk(
        score=score,
        signals=signals,
        evidence_reasons=tuple(reasons),
        missing_inputs=tuple(missing),
        source="heuristic_signals",
    )


def estimate_propagation_risk(
    impact_report: ImpactReport,
    component_metrics: dict[str, ComponentMetrics],
    include_co_change_signal: bool = True,
) -> PropagationRisk:
    """Estimate downstream ripple risk strictly from structural impact (and separate co-change note)."""
    reasons: list[str] = []
    missing: list[str] = []

    prod_direct = [
        n
        for n in impact_report.impacted_nodes.values()
        if not n.is_test_class and n.distance == 1
    ]
    prod_indirect = [
        n
        for n in impact_report.impacted_nodes.values()
        if not n.is_test_class and n.distance >= 2
    ]
    direct_syntax = [n for n in prod_direct if n.weakest_provenance == "syntax_direct"]

    total_prod = sum(1 for m in component_metrics.values() if not m.is_test_class)
    affected_prod_count = len(prod_direct) + len(prod_indirect)
    affected_ratio = _clamp01(affected_prod_count / max(total_prod - len(impact_report.changed_classes), 1))

    direct_sig = _clamp01(math.log1p(len(prod_direct)) / math.log1p(10))
    indirect_sig = _clamp01(math.log1p(len(prod_indirect)) / math.log1p(20))
    syntax_share = _clamp01(len(direct_syntax) / len(prod_direct)) if prod_direct else 0.0

    # Max PageRank among reached downstream production dependents (amplification hub indicator)
    max_downstream_pr = max(
        (
            component_metrics[n.qualified_name].pagerank
            for n in (*prod_direct, *prod_indirect)
            if n.qualified_name in component_metrics
        ),
        default=0.0,
    )
    hub_sig = _clamp01(max_downstream_pr * 4.0)

    reasons.append(
        f"Structural reach within max_hops={impact_report.max_hops}: "
        f"{len(prod_direct)} direct ({len(direct_syntax)} syntax_direct), {len(prod_indirect)} indirect prod classes"
    )
    if max_downstream_pr > 0:
        reasons.append(f"Highest downstream PageRank={max_downstream_pr:.4f}")

    signals: dict[str, float] = {
        "direct_prod_norm": direct_sig,
        "indirect_prod_norm": indirect_sig,
        "affected_prod_ratio": affected_ratio,
        "direct_syntax_share": syntax_share,
        "downstream_hub_norm": hub_sig,
    }

    weighted_total = 0.35 * direct_sig + 0.20 * indirect_sig + 0.20 * affected_ratio + 0.15 * hub_sig
    weight_sum = 0.90

    if include_co_change_signal:
        if impact_report.co_change_candidates:
            max_jac = max(c.jaccard for c in impact_report.co_change_candidates)
            co_sig = _clamp01(max_jac)
            signals["max_historical_co_change_jaccard"] = co_sig
            weighted_total += 0.10 * co_sig
            weight_sum += 0.10
            reasons.append(
                f"Separate historical co-change: {len(impact_report.co_change_candidates)} candidate(s), max jaccard={max_jac:.2f}"
            )
        else:
            missing.append("historical_co_change_edges")

    score = _clamp01(weighted_total / weight_sum)
    return PropagationRisk(
        score=score,
        signals=signals,
        evidence_reasons=tuple(reasons),
        missing_inputs=tuple(missing),
    )

