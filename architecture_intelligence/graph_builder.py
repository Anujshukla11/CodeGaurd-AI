"""Layered Java architecture graph builder reusing `repository_analyzer` entities.

Separates distinct relationship layers explicitly so structural dependencies,
method calls, test links, and historical Git co-changes are never conflated:
- `class_graph`: directed class/interface graph built via `build_dependency_graph`,
  enriched with `edge_layer`, `edge_layers`, and `is_test_edge`.
- `method_call_graph`: directed overload-safe `signature_key` call graph with
  resolution provenance (`syntax_direct` vs `inferred_heuristic`) and
  `resolution_kind` (`this_field`, `field`, `this_intra`, `super`,
  `static_or_class`, `intra_class`, `inferred_same_pkg_or_import`).
- `co_change_graph`: separate undirected Git co-change graph mined strictly from
  commits before `cutoff_ts` (excluding bulk commits). Never merged into
  `class_graph`, `method_call_graph`, or `package_graph`.
- `package_graph`: aggregated production-to-production package dependencies.
- `test_to_prod_edges`: sorted `(test_class, prod_class, provenance)` tuples.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path

from git import InvalidGitRepositoryError, NoSuchPathError, Repo
import networkx as nx

from repository_analyzer.dependency_graph import (
    _GENERIC_METHOD_NAMES,
    _PROVENANCE_RANK,
    _resolve_target_class,
    build_dependency_graph,
)
from repository_analyzer.models import JavaClass, JavaFileInfo, JavaMethod

_CONTRACT_EDGE_TYPES = frozenset({"extends", "implements", "overrides"})
_STRUCTURAL_EDGE_TYPES = frozenset(
    {
        "field_type",
        "param_type",
        "return_type",
        "throws_type",
        "generic_type",
        "test_annotation",
        "instantiates",
        "imports",
        "imports_static",
    }
)

_LAYER_PRIORITY: dict[str, int] = {
    "wildcard": 1,
    "call_inferred": 2,
    "test_link": 3,
    "structural": 4,
    "call_direct": 5,
    "contract": 6,
}


@dataclass(frozen=True)
class ArchitectureGraph:
    """Multi-layer representation of a Java repository's architecture."""

    class_graph: nx.DiGraph
    method_call_graph: nx.DiGraph
    co_change_graph: nx.Graph
    package_graph: nx.DiGraph
    test_to_prod_edges: tuple[tuple[str, str, str], ...] = ()
    file_to_classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    cutoff_ts: int | None = None
    co_change_stats: dict[str, int] = field(default_factory=dict)


def _classify_edge_layers(
    edge_types: tuple[str, ...],
    provenance: str,
    src_is_test: bool,
    dst_is_test: bool,
) -> tuple[str, tuple[str, ...]]:
    """Assign primary `edge_layer` and sorted `edge_layers` without collapsing test edges."""
    layers: set[str] = set()
    for etype in edge_types:
        if etype in _CONTRACT_EDGE_TYPES:
            layers.add("contract")
        elif etype in _STRUCTURAL_EDGE_TYPES:
            layers.add("structural")
        elif etype == "calls":
            layers.add("call_direct" if provenance == "syntax_direct" else "call_inferred")
        elif etype == "imports_pkg":
            layers.add("wildcard")
    if src_is_test and not dst_is_test:
        layers.add("test_link")
    if not layers:
        layers.add("wildcard" if provenance == "package_wildcard" else "structural")
    ordered = tuple(sorted(layers, key=lambda lyr: -_LAYER_PRIORITY.get(lyr, 0)))
    return ordered[0], ordered


def _add_method_call_edge(
    graph: nx.DiGraph,
    src_key: str,
    dst_key: str,
    provenance: str,
    resolution_kind: str,
    ambiguous_overload: bool = False,
) -> None:
    """Add or upgrade a directed method-call edge keeping strongest provenance."""
    if src_key == dst_key:
        return
    if graph.has_edge(src_key, dst_key):
        data = graph[src_key][dst_key]
        existing_prov = str(data.get("provenance", "inferred_heuristic"))
        if _PROVENANCE_RANK[provenance] > _PROVENANCE_RANK[existing_prov]:
            data["provenance"] = provenance
            data["resolution_kind"] = resolution_kind
            data["ambiguous_overload"] = ambiguous_overload
        elif (
            _PROVENANCE_RANK[provenance] == _PROVENANCE_RANK[existing_prov]
            and data.get("ambiguous_overload")
            and not ambiguous_overload
        ):
            data["resolution_kind"] = resolution_kind
            data["ambiguous_overload"] = False
    else:
        graph.add_edge(
            src_key,
            dst_key,
            edge_type="calls_method",
            provenance=provenance,
            resolution_kind=resolution_kind,
            ambiguous_overload=ambiguous_overload,
        )


def _link_target_overloads(
    graph: nx.DiGraph,
    src_key: str,
    target_cls: JavaClass,
    method_name: str,
    base_provenance: str,
    resolution_kind: str,
) -> bool:
    """Link `src_key` to matching overload(s) on `target_cls`; downgrade ambiguity honestly."""
    candidates = [m for m in target_cls.methods if not m.is_constructor and m.name == method_name]
    if not candidates:
        return False
    ambiguous = len(candidates) > 1
    effective_prov = (
        "inferred_heuristic" if (ambiguous and base_provenance == "syntax_direct") else base_provenance
    )
    for target_m in candidates:
        _add_method_call_edge(
            graph,
            src_key,
            target_m.signature_key,
            provenance=effective_prov,
            resolution_kind=resolution_kind,
            ambiguous_overload=ambiguous,
        )
    return True


def build_method_call_graph(parsed_files: list[JavaFileInfo]) -> nx.DiGraph:
    """Build an overload-safe `signature_key` method-call graph across parsed Java files.

    Uses `this.<field>` and bare `<field>` bindings from `JavaClass.field_type_map`.
    Note: bare `<field>.m()` resolution does not track local-variable/parameter shadowing,
    and multiple matching overloads are downgraded to `inferred_heuristic`
    (`ambiguous_overload=True`) instead of pretending exact call-site disambiguation.
    """
    graph = nx.DiGraph()
    by_qualified: dict[str, JavaClass] = {}
    by_package: dict[str, list[JavaClass]] = {}
    by_simple: dict[str, list[JavaClass]] = {}
    file_by_class: dict[str, JavaFileInfo] = {}
    method_to_targets: dict[str, list[tuple[JavaClass, JavaMethod]]] = {}

    for f_info in parsed_files:
        for cls in f_info.classes:
            by_qualified[cls.qualified_name] = cls
            file_by_class[cls.qualified_name] = f_info
            by_package.setdefault(cls.package, []).append(cls)
            by_simple.setdefault(cls.name.split(".")[-1], []).append(cls)
            for method in cls.methods:
                graph.add_node(
                    method.signature_key,
                    class_qname=cls.qualified_name,
                    method_name=method.name,
                    signature=method.signature,
                    is_test=method.is_test,
                    is_constructor=method.is_constructor,
                    cyclomatic_complexity=method.cyclomatic_complexity,
                    file_path=f_info.file_path,
                    parameters_count=method.parameters_count,
                )
                if not method.is_constructor:
                    method_to_targets.setdefault(method.name, []).append((cls, method))

    for qname, cls in by_qualified.items():
        f_info = file_by_class[qname]
        field_type_lookup = dict(cls.field_type_map)

        # Allowed heuristic scope mirrors `dependency_graph.py`
        scope_classes: set[str] = set()
        for imp in f_info.imports:
            if imp.endswith(".*"):
                for target in by_package.get(imp[:-2], ()):
                    scope_classes.add(target.qualified_name)
            elif imp in by_qualified:
                scope_classes.add(imp)
            else:
                parent_cls = imp.rsplit(".", 1)[0] if "." in imp else ""
                if parent_cls in by_qualified:
                    scope_classes.add(parent_cls)
        for peer in by_package.get(cls.package, ()):
            if peer.qualified_name != qname:
                scope_classes.add(peer.qualified_name)

        resolved_supers: list[str] = []
        if cls.superclass:
            resolved_supers.extend(
                _resolve_target_class(cls.superclass, f_info, by_qualified, by_package, by_simple)
            )
            scope_classes.update(resolved_supers)
        for iface in cls.interfaces:
            scope_classes.update(
                _resolve_target_class(iface, f_info, by_qualified, by_package, by_simple)
            )

        own_method_names = {m.name for m in cls.methods if not m.is_constructor}

        for method in cls.methods:
            src_key = method.signature_key
            resolved_method_names: set[str] = set()

            # Pass 1: explicit receivers (`this`, `super`, `this.<field>`, `<Class>`, `<field>`)
            for call in method.calls:
                if "." not in call:
                    continue
                recv, mname = call.rsplit(".", 1)
                if recv == "this":
                    resolved_method_names.add(mname)
                    if not _link_target_overloads(
                        graph, src_key, cls, mname, "syntax_direct", "this_intra"
                    ):
                        for sup_qname in resolved_supers:
                            _link_target_overloads(
                                graph,
                                src_key,
                                by_qualified[sup_qname],
                                mname,
                                "syntax_direct",
                                "this_inherited",
                            )
                    continue
                if recv == "super":
                    resolved_method_names.add(mname)
                    for sup_qname in resolved_supers:
                        _link_target_overloads(
                            graph,
                            src_key,
                            by_qualified[sup_qname],
                            mname,
                            "syntax_direct",
                            "super",
                        )
                    continue
                if recv.startswith("this."):
                    fname = recv[5:]
                    ftype = field_type_lookup.get(fname)
                    if ftype is not None:
                        resolved_method_names.add(mname)
                        for tgt_qname in _resolve_target_class(
                            ftype, f_info, by_qualified, by_package, by_simple
                        ):
                            _link_target_overloads(
                                graph,
                                src_key,
                                by_qualified[tgt_qname],
                                mname,
                                "syntax_direct",
                                "this_field",
                            )
                    continue

                resolved_recv = _resolve_target_class(
                    recv, f_info, by_qualified, by_package, by_simple
                )
                if resolved_recv:
                    resolved_method_names.add(mname)
                    for tgt_qname in resolved_recv:
                        _link_target_overloads(
                            graph,
                            src_key,
                            by_qualified[tgt_qname],
                            mname,
                            "syntax_direct",
                            "static_or_class",
                        )
                    continue

                ftype = field_type_lookup.get(recv)
                if ftype is not None:
                    resolved_method_names.add(mname)
                    for tgt_qname in _resolve_target_class(
                        ftype, f_info, by_qualified, by_package, by_simple
                    ):
                        _link_target_overloads(
                            graph,
                            src_key,
                            by_qualified[tgt_qname],
                            mname,
                            "syntax_direct",
                            "field",
                        )

            # Pass 2: bare calls (`helper()` or unresolved local-variable `c.foo()` fallback)
            for call in method.calls:
                if "." in call:
                    continue
                mname = call
                if mname in resolved_method_names:
                    continue
                if mname in own_method_names:
                    _link_target_overloads(
                        graph, src_key, cls, mname, "syntax_direct", "intra_class"
                    )
                    continue
                if mname in _GENERIC_METHOD_NAMES:
                    continue
                for tgt_cls, tgt_m in method_to_targets.get(mname, ()):
                    if tgt_cls.qualified_name in scope_classes:
                        _add_method_call_edge(
                            graph,
                            src_key,
                            tgt_m.signature_key,
                            provenance="inferred_heuristic",
                            resolution_kind="inferred_same_pkg_or_import",
                            ambiguous_overload=False,
                        )

    return graph


def build_package_graph(
    class_graph: nx.DiGraph,
    include_wildcard_edges: bool = False,
) -> nx.DiGraph:
    """Aggregate production-to-production dependencies at the Java package level."""
    pkg_graph = nx.DiGraph()
    for _, data in class_graph.nodes(data=True):
        if data.get("is_test_class"):
            continue
        pkg = str(data.get("package", ""))
        if pkg not in pkg_graph:
            pkg_graph.add_node(pkg, prod_class_count=0)
        pkg_graph.nodes[pkg]["prod_class_count"] += 1

    for src, dst, edata in class_graph.edges(data=True):
        if class_graph.nodes[src].get("is_test_class") or class_graph.nodes[dst].get("is_test_class"):
            continue
        prov = str(edata.get("provenance", "syntax_direct"))
        if prov == "package_wildcard" and not include_wildcard_edges:
            continue
        src_pkg = str(class_graph.nodes[src].get("package", ""))
        dst_pkg = str(class_graph.nodes[dst].get("package", ""))
        if src_pkg == dst_pkg:
            continue
        if pkg_graph.has_edge(src_pkg, dst_pkg):
            pe = pkg_graph[src_pkg][dst_pkg]
            pe["edge_count"] += 1
            if _PROVENANCE_RANK[prov] > _PROVENANCE_RANK[pe["strongest_provenance"]]:
                pe["strongest_provenance"] = prov
        else:
            pkg_graph.add_edge(src_pkg, dst_pkg, edge_count=1, strongest_provenance=prov)

    return pkg_graph


def mine_co_change_graph(
    repo_path: str | Path,
    file_to_classes: dict[str, tuple[str, ...]],
    cutoff_ts: int | None = None,
    max_commits: int = 500,
    max_files_per_commit: int = 20,
    min_co_change_count: int = 2,
    java_only: bool = True,
) -> tuple[nx.Graph, dict[str, int]]:
    """Mine historical class co-changes strictly from past Git commits (`< cutoff_ts`).

    Returns a separate undirected graph with `provenance="historical_cochange"` and
    scan summary statistics. Never mutates or merges into `class_graph`.
    """
    path = Path(repo_path)
    if not path.exists():
        raise FileNotFoundError(f"Repository path does not exist: {path}")
    try:
        repo = Repo(path, search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise ValueError(f"Path is not a valid Git repository: {path}") from exc

    norm_map = {k.replace("\\", "/"): v for k, v in file_to_classes.items()}
    class_support: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()
    stats = {
        "commits_scanned": 0,
        "commits_skipped_future": 0,
        "commits_skipped_bulk": 0,
        "commits_used": 0,
    }

    for commit in repo.iter_commits(max_count=max_commits):
        stats["commits_scanned"] += 1
        if cutoff_ts is not None and int(commit.committed_date) >= cutoff_ts:
            stats["commits_skipped_future"] += 1
            continue

        touched_files = [
            str(fp).replace("\\", "/")
            for fp in commit.stats.files.keys()
            if (not java_only or str(fp).endswith(".java"))
        ]
        if len(touched_files) > max_files_per_commit:
            stats["commits_skipped_bulk"] += 1
            continue

        touched_classes: set[str] = set()
        for fp in touched_files:
            touched_classes.update(norm_map.get(fp, ()))
        if len(touched_classes) < 2:
            continue

        stats["commits_used"] += 1
        for cls_name in touched_classes:
            class_support[cls_name] += 1
        for a, b in combinations(sorted(touched_classes), 2):
            pair_counts[(a, b)] += 1

    co_graph = nx.Graph()
    for (a, b), count in sorted(pair_counts.items()):
        if count < min_co_change_count:
            continue
        sup_a = class_support[a]
        sup_b = class_support[b]
        denom = sup_a + sup_b - count
        jaccard = round(count / denom, 4) if denom > 0 else 0.0
        co_graph.add_edge(
            a,
            b,
            co_change_count=int(count),
            support_a=int(sup_a),
            support_b=int(sup_b),
            jaccard=jaccard,
            provenance="historical_cochange",
        )
        co_graph.nodes[a]["support_commits"] = int(sup_a)
        co_graph.nodes[b]["support_commits"] = int(sup_b)

    return co_graph, stats


def build_architecture_graph(
    parsed_files: list[JavaFileInfo],
    repo_path: str | Path | None = None,
    cutoff_ts: int | None = None,
    include_wildcard_imports: bool = False,
    max_co_change_commits: int = 500,
    max_files_per_commit: int = 20,
    min_co_change_count: int = 2,
) -> ArchitectureGraph:
    """Build the layered `ArchitectureGraph` reusing `repository_analyzer` AST & graph outputs."""
    class_graph = build_dependency_graph(
        parsed_files,
        include_wildcard_imports=include_wildcard_imports,
    )

    file_to_classes_list: dict[str, list[str]] = {}
    for f_info in parsed_files:
        norm_path = f_info.file_path.replace("\\", "/")
        classes = [c.qualified_name for c in f_info.classes]
        if classes:
            file_to_classes_list[norm_path] = classes
    file_to_classes = {k: tuple(sorted(set(v))) for k, v in file_to_classes_list.items()}

    test_to_prod: list[tuple[str, str, str]] = []
    for src, dst, edata in class_graph.edges(data=True):
        src_is_test = bool(class_graph.nodes[src].get("is_test_class"))
        dst_is_test = bool(class_graph.nodes[dst].get("is_test_class"))
        edge_types = tuple(edata.get("edge_types", ()))
        prov = str(edata.get("provenance", "syntax_direct"))
        primary_layer, all_layers = _classify_edge_layers(edge_types, prov, src_is_test, dst_is_test)
        edata["edge_layer"] = primary_layer
        edata["edge_layers"] = all_layers
        edata["is_test_edge"] = src_is_test or dst_is_test
        if src_is_test and not dst_is_test and prov != "package_wildcard":
            test_to_prod.append((src, dst, prov))

    method_call_graph = build_method_call_graph(parsed_files)
    package_graph = build_package_graph(
        class_graph,
        include_wildcard_edges=include_wildcard_imports,
    )

    if repo_path is not None:
        co_change_graph, co_stats = mine_co_change_graph(
            repo_path=repo_path,
            file_to_classes=file_to_classes,
            cutoff_ts=cutoff_ts,
            max_commits=max_co_change_commits,
            max_files_per_commit=max_files_per_commit,
            min_co_change_count=min_co_change_count,
        )
    else:
        co_change_graph = nx.Graph()
        co_stats = {
            "commits_scanned": 0,
            "commits_skipped_future": 0,
            "commits_skipped_bulk": 0,
            "commits_used": 0,
        }

    return ArchitectureGraph(
        class_graph=class_graph,
        method_call_graph=method_call_graph,
        co_change_graph=co_change_graph,
        package_graph=package_graph,
        test_to_prod_edges=tuple(sorted(test_to_prod)),
        file_to_classes=file_to_classes,
        cutoff_ts=cutoff_ts,
        co_change_stats=co_stats,
    )

