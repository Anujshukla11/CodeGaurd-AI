"""Justified structural, coupling, centrality, and cohesion metrics (`D-010`).

Production metrics (`Ca`, `Ce`, `Instability`, `PageRank`, `Betweenness`) are
computed strictly on the production-only, non-wildcard subgraph so test suites
and `import pkg.*;` statements never inflate architectural coupling.

`call_cohesion_proxy` measures internal connectivity between a class's own
non-constructor methods via `method_call_graph`:
    `1.0 - (connected_components - 1) / (num_methods - 1)`
It is explicitly NOT field-access LCOM4, because method-level field read/write
tracking is not yet extracted by `repository_analyzer`.
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from architecture_intelligence.graph_builder import ArchitectureGraph


@dataclass(frozen=True)
class ComponentMetrics:
    """Architectural signal bundle for a single Java class or interface."""

    qualified_name: str
    package: str
    is_test_class: bool
    afferent_coupling: int
    efferent_coupling: int
    instability: float | None
    pagerank: float
    betweenness_centrality: float | None
    call_cohesion_proxy: float | None
    methods_count: int
    max_complexity: int
    mean_complexity: float
    has_direct_test_link: bool
    linked_test_count: int
    direct_linked_test_count: int


def _build_prod_subgraph(
    class_graph: nx.DiGraph,
    include_inferred_edges: bool = True,
) -> nx.DiGraph:
    """Extract production-only, non-wildcard dependency subgraph for coupling/centrality."""
    prod_graph = nx.DiGraph()
    for node, data in class_graph.nodes(data=True):
        if not data.get("is_test_class"):
            prod_graph.add_node(node, **data)

    for src, dst, edata in class_graph.edges(data=True):
        if src not in prod_graph or dst not in prod_graph:
            continue
        prov = str(edata.get("provenance", "syntax_direct"))
        if prov == "package_wildcard":
            continue
        if prov == "inferred_heuristic" and not include_inferred_edges:
            continue
        prod_graph.add_edge(src, dst, **edata)
    return prod_graph


def _compute_call_cohesion_proxy(
    method_call_graph: nx.DiGraph,
    cls_qname: str,
) -> float | None:
    """Compute normalized internal method-call cohesion proxy in `[0.0, 1.0]`.

    Returns `None` when the class has fewer than 2 non-constructor methods.
    """
    own_methods = [
        mkey
        for mkey, mdata in method_call_graph.nodes(data=True)
        if mdata.get("class_qname") == cls_qname and not mdata.get("is_constructor")
    ]
    n_methods = len(own_methods)
    if n_methods < 2:
        return None

    own_set = set(own_methods)
    ug = nx.Graph()
    ug.add_nodes_from(own_methods)
    for src in own_methods:
        for dst in method_call_graph.successors(src):
            if dst in own_set and dst != src:
                ug.add_edge(src, dst)

    num_components = nx.number_connected_components(ug)
    return round(1.0 - (num_components - 1) / (n_methods - 1), 4)


def _method_complexity_stats(
    method_call_graph: nx.DiGraph,
    cls_qname: str,
) -> tuple[int, float]:
    """Return `(max_complexity, mean_complexity)` across methods of `cls_qname`."""
    values = [
        int(mdata.get("cyclomatic_complexity", 1))
        for _, mdata in method_call_graph.nodes(data=True)
        if mdata.get("class_qname") == cls_qname
    ]
    if not values:
        return 1, 1.0
    return max(values), round(sum(values) / len(values), 4)


def compute_component_metrics(
    arch_graph: ArchitectureGraph,
    include_inferred_edges: bool = True,
    max_betweenness_nodes: int = 1500,
) -> dict[str, ComponentMetrics]:
    """Compute architectural metrics for every class in `arch_graph.class_graph`."""
    cg = arch_graph.class_graph
    mcg = arch_graph.method_call_graph
    prod_graph = _build_prod_subgraph(cg, include_inferred_edges=include_inferred_edges)
    n_prod = prod_graph.number_of_nodes()

    if n_prod == 0:
        pagerank_map: dict[str, float] = {}
        betweenness_map: dict[str, float] | None = {}
    else:
        if prod_graph.number_of_edges() > 0:
            pagerank_map = nx.pagerank(prod_graph)
        else:
            pagerank_map = {n: 1.0 / n_prod for n in prod_graph.nodes()}

        if 3 <= n_prod <= max_betweenness_nodes:
            betweenness_map = nx.betweenness_centrality(prod_graph, normalized=True)
        else:
            betweenness_map = None

    linked_tests_all: dict[str, set[str]] = {}
    linked_tests_direct: dict[str, set[str]] = {}
    for test_cls, prod_cls, prov in arch_graph.test_to_prod_edges:
        if prov == "inferred_heuristic" and not include_inferred_edges:
            continue
        linked_tests_all.setdefault(prod_cls, set()).add(test_cls)
        if prov == "syntax_direct":
            linked_tests_direct.setdefault(prod_cls, set()).add(test_cls)

    results: dict[str, ComponentMetrics] = {}
    for qname, ndata in sorted(cg.nodes(data=True)):
        is_test = bool(ndata.get("is_test_class"))
        if is_test:
            ca = 0
            ce = 0
            instability: float | None = None
            pr = 0.0
            bw: float | None = None
        else:
            ca = int(prod_graph.in_degree(qname))
            ce = int(prod_graph.out_degree(qname))
            instability = round(ce / (ca + ce), 4) if (ca + ce) > 0 else None
            pr = round(float(pagerank_map.get(qname, 0.0)), 6)
            bw = round(float(betweenness_map[qname]), 6) if betweenness_map is not None else None

        cohesion = _compute_call_cohesion_proxy(mcg, qname)
        max_cc, mean_cc = _method_complexity_stats(mcg, qname)
        all_t = linked_tests_all.get(qname, set())
        direct_t = linked_tests_direct.get(qname, set())

        results[qname] = ComponentMetrics(
            qualified_name=qname,
            package=str(ndata.get("package", "")),
            is_test_class=is_test,
            afferent_coupling=ca,
            efferent_coupling=ce,
            instability=instability,
            pagerank=pr,
            betweenness_centrality=bw,
            call_cohesion_proxy=cohesion,
            methods_count=int(ndata.get("methods_count", 0)),
            max_complexity=max_cc,
            mean_complexity=mean_cc,
            has_direct_test_link=bool(direct_t),
            linked_test_count=len(all_t),
            direct_linked_test_count=len(direct_t),
        )

    return results


def summarize_architecture_metrics(
    arch_graph: ArchitectureGraph,
    metrics: dict[str, ComponentMetrics] | None = None,
) -> dict[str, object]:
    """Return compact summary statistics for reporting and dashboards."""
    comp = metrics if metrics is not None else compute_component_metrics(arch_graph)
    prod = [m for m in comp.values() if not m.is_test_class]
    tests = [m for m in comp.values() if m.is_test_class]
    prov_counts: dict[str, int] = {}
    for _, _, edata in arch_graph.class_graph.edges(data=True):
        prov = str(edata.get("provenance", "syntax_direct"))
        prov_counts[prov] = prov_counts.get(prov, 0) + 1

    return {
        "num_prod_classes": len(prod),
        "num_test_classes": len(tests),
        "num_class_edges": arch_graph.class_graph.number_of_edges(),
        "num_method_nodes": arch_graph.method_call_graph.number_of_nodes(),
        "num_method_edges": arch_graph.method_call_graph.number_of_edges(),
        "num_packages": arch_graph.package_graph.number_of_nodes(),
        "num_package_edges": arch_graph.package_graph.number_of_edges(),
        "num_co_change_edges": arch_graph.co_change_graph.number_of_edges(),
        "class_edge_provenance_counts": prov_counts,
        "prod_with_direct_test_link": sum(1 for m in prod if m.has_direct_test_link),
        "max_afferent_coupling": max((m.afferent_coupling for m in prod), default=0),
        "max_efferent_coupling": max((m.efferent_coupling for m in prod), default=0),
        "co_change_stats": dict(arch_graph.co_change_stats),
    }

