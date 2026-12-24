"""Java class-level dependency graph construction and impact-distance analysis."""

from __future__ import annotations

from collections import deque
import logging
import re

import networkx as nx

from repository_analyzer.framework_refs import extract_spring_test_annotation_targets
from repository_analyzer.models import JavaClass, JavaFileInfo

logger = logging.getLogger(__name__)

_PROVENANCE_RANK: dict[str, int] = {
    "package_wildcard": 1,
    "inferred_heuristic": 2,
    "syntax_direct": 3,
}

_PRIMITIVE_TOKENS = frozenset(
    {"boolean", "byte", "short", "int", "long", "float", "double", "char", "void"}
)
_TYPE_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")

# Common Object / collection method names excluded from unlinked heuristic call matching
# to prevent spurious edges across unrelated classes.
_GENERIC_METHOD_NAMES = frozenset(
    {
        "toString",
        "equals",
        "hashCode",
        "compareTo",
        "clone",
        "get",
        "set",
        "add",
        "remove",
        "size",
        "isEmpty",
        "clear",
        "contains",
        "iterator",
        "close",
        "run",
        "init",
        "main",
    }
)


def _resolve_target_class(
    symbol: str,
    src_file: JavaFileInfo,
    by_qualified: dict[str, JavaClass],
    by_package: dict[str, list[JavaClass]],
    by_simple: dict[str, list[JavaClass]],
) -> list[str]:
    """Resolve a simple or qualified Java type name to matching repository class names."""
    clean = symbol.split("<", 1)[0].strip()
    if not clean:
        return []
    if clean in by_qualified:
        return [clean]

    # 1. Explicit class imports
    for imp in src_file.imports:
        if imp.endswith("." + clean) and imp in by_qualified:
            return [imp]

    # 2. Same-package class
    if src_file.package:
        candidate = f"{src_file.package}.{clean}"
        if candidate in by_qualified:
            return [candidate]

    # 3. Wildcard package imports
    for imp in src_file.imports:
        if imp.endswith(".*"):
            pkg = imp[:-2]
            for cls in by_package.get(pkg, ()):
                if cls.name == clean or cls.name.endswith("." + clean):
                    return [cls.qualified_name]

    # 4. Unique simple-name fallback within repository
    matches = by_simple.get(clean, [])
    if len(matches) == 1:
        return [matches[0].qualified_name]

    return []


def _split_type_tokens(type_expr: str | None) -> list[str]:
    """Extract candidate non-primitive Java type tokens from a type string (incl. generics)."""
    if not type_expr:
        return []
    return [tok for tok in _TYPE_TOKEN_RE.findall(type_expr) if tok not in _PRIMITIVE_TOKENS]


def _add_typed_edge(
    graph: nx.DiGraph,
    src: str,
    dst: str,
    edge_type: str,
    weight: float,
    provenance: str = "syntax_direct",
) -> None:
    """Add or enrich a directed dependency edge `src -> dst` with provenance tracking.

    Provenance values:
    - `"syntax_direct"`: explicit import, extends/implements, field/param/return/throws
      type, instantiation, receiver-resolved call, or `@Override` match.
    - `"inferred_heuristic"`: unqualified call-name match or unannotated override match.
    - `"package_wildcard"`: wildcard `import pkg.*;` expansion (excluded by default).
    """
    if src == dst:
        return
    if provenance not in _PROVENANCE_RANK:
        raise ValueError(f"Unknown edge provenance: '{provenance}'")

    if graph.has_edge(src, dst):
        data = graph[src][dst]
        types = set(data.get("edge_types", ()))
        types.add(edge_type)
        data["edge_types"] = tuple(sorted(types))
        provs = set(data.get("provenances", ()))
        provs.add(provenance)
        data["provenances"] = tuple(sorted(provs, key=lambda p: -_PROVENANCE_RANK[p]))
        data["provenance"] = data["provenances"][0]
        data["weight"] = max(float(data.get("weight", 0.0)), weight)
    else:
        graph.add_edge(
            src,
            dst,
            edge_types=(edge_type,),
            provenance=provenance,
            provenances=(provenance,),
            weight=weight,
        )


def _collect_class_reference_tokens(cls: JavaClass) -> tuple[set[str], set[str]]:
    """Collect simple/qualified type tokens and bare call names actually used by `cls`."""
    type_tokens: set[str] = set()
    bare_calls: set[str] = set()

    def _add_type(expr: str | None) -> None:
        if not expr:
            return
        type_tokens.add(expr)
        for tok in _split_type_tokens(expr):
            type_tokens.add(tok)

    _add_type(cls.superclass)
    for item in (*cls.interfaces, *cls.extended_interfaces, *cls.field_types, *cls.generic_arg_types):
        _add_type(item)
    for _, _, lit_type in cls.annotation_class_literals:
        _add_type(lit_type)
    for method in cls.methods:
        _add_type(method.return_type)
        for item in (
            *method.parameter_types,
            *method.thrown_types,
            *method.instantiated_types,
            *method.generic_arg_types,
            *method.referenced_types,
        ):
            _add_type(item)
        for call in method.calls:
            if "." in call:
                recv, mname = call.rsplit(".", 1)
                if recv not in ("this", "super"):
                    _add_type(recv)
                bare_calls.add(mname)
            else:
                bare_calls.add(call)
    return type_tokens, bare_calls


def _nested_class_uses_import(
    imp: str,
    type_tokens: set[str],
    bare_calls: set[str],
    is_static_member: bool = False,
) -> bool:
    """Return True if a nested class genuinely references `imp` (or its static member)."""
    imp_simple = imp.rsplit(".", 1)[-1]
    if is_static_member:
        parent_simple = imp.rsplit(".", 1)[0].rsplit(".", 1)[-1] if "." in imp else ""
        return (imp_simple in bare_calls) or (parent_simple in type_tokens)
    return (imp in type_tokens) or (imp_simple in type_tokens)


def build_dependency_graph(
    parsed_files: list[JavaFileInfo],
    include_wildcard_imports: bool = False,
) -> nx.DiGraph:
    """Construct a directed, provenance-tagged class-dependency graph across parsed Java files.

    An edge `A -> B` means class `A` depends on class `B` via structural contracts
    (imports, inheritance, overrides, field/parameter/return/throws types, instantiation)
    or heuristic method-call matches.

    Args:
        parsed_files: Parsed Java file AST records.
        include_wildcard_imports: When False (default), `import pkg.*;` is still used for
            type resolution without adding dense `imports_pkg` clique edges across packages.
    """
    graph = nx.DiGraph()

    by_qualified: dict[str, JavaClass] = {}
    by_package: dict[str, list[JavaClass]] = {}
    by_simple: dict[str, list[JavaClass]] = {}
    method_to_classes: dict[str, list[JavaClass]] = {}
    file_by_class: dict[str, JavaFileInfo] = {}

    for f_info in parsed_files:
        for cls in f_info.classes:
            by_qualified[cls.qualified_name] = cls
            file_by_class[cls.qualified_name] = f_info
            by_package.setdefault(cls.package, []).append(cls)
            simple = cls.name.split(".")[-1]
            by_simple.setdefault(simple, []).append(cls)
            for method in cls.methods:
                method_to_classes.setdefault(method.name, []).append(cls)

            graph.add_node(
                cls.qualified_name,
                file_path=f_info.file_path,
                package=cls.package,
                simple_name=cls.name,
                kind=cls.kind,
                is_test_class=cls.is_test_class,
                methods_count=len(cls.methods),
            )

    for qname, cls in by_qualified.items():
        f_info = file_by_class[qname]
        imported_or_pkg_targets: set[str] = set()
        resolved_supertypes: set[str] = set()
        own_method_names = {m.name for m in cls.methods}

        is_nested = "." in cls.name
        nested_type_tokens, nested_bare_calls = (
            _collect_class_reference_tokens(cls) if is_nested else (set(), set())
        )

        # 1. Explicit imports (and optional wildcard imports — disabled by default to avoid cliques).
        # Nested classes only receive file-level import edges when they actually reference the type.
        for imp in f_info.imports:
            if imp.endswith(".*"):
                pkg = imp[:-2]
                for target in by_package.get(pkg, ()):
                    imported_or_pkg_targets.add(target.qualified_name)
                    if include_wildcard_imports and (
                        not is_nested
                        or _nested_class_uses_import(
                            target.qualified_name, nested_type_tokens, nested_bare_calls
                        )
                    ):
                        _add_typed_edge(
                            graph,
                            qname,
                            target.qualified_name,
                            "imports_pkg",
                            0.35,
                            provenance="package_wildcard",
                        )
            elif imp in by_qualified:
                if not is_nested or _nested_class_uses_import(
                    imp, nested_type_tokens, nested_bare_calls
                ):
                    imported_or_pkg_targets.add(imp)
                    _add_typed_edge(graph, qname, imp, "imports", 0.85, provenance="syntax_direct")
            else:
                parent_cls = imp.rsplit(".", 1)[0] if "." in imp else ""
                if parent_cls in by_qualified:
                    if not is_nested or _nested_class_uses_import(
                        imp, nested_type_tokens, nested_bare_calls, is_static_member=True
                    ):
                        imported_or_pkg_targets.add(parent_cls)
                        _add_typed_edge(
                            graph, qname, parent_cls, "imports_static", 0.85, provenance="syntax_direct"
                        )

        for peer in by_package.get(cls.package, ()):
            if peer.qualified_name != qname:
                imported_or_pkg_targets.add(peer.qualified_name)

        # 2. Inheritance & interface contract edges
        if cls.superclass:
            for target_qname in _resolve_target_class(
                cls.superclass, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                resolved_supertypes.add(target_qname)
                _add_typed_edge(graph, qname, target_qname, "extends", 1.0, provenance="syntax_direct")

        for iface in cls.interfaces:
            for target_qname in _resolve_target_class(
                iface, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                resolved_supertypes.add(target_qname)
                _add_typed_edge(
                    graph, qname, target_qname, "implements", 0.95, provenance="syntax_direct"
                )

        # Interfaces extend interfaces (distinct from class `implements` semantics)
        for ext_iface in cls.extended_interfaces:
            for target_qname in _resolve_target_class(
                ext_iface, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                resolved_supertypes.add(target_qname)
                _add_typed_edge(
                    graph, qname, target_qname, "extends", 1.0, provenance="syntax_direct"
                )

        # 3. Structural field-type & class generic type-argument edges
        for ftype in cls.field_types:
            for target_qname in _resolve_target_class(
                ftype, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                _add_typed_edge(
                    graph, qname, target_qname, "field_type", 0.95, provenance="syntax_direct"
                )

        for gtype in cls.generic_arg_types:
            for target_qname in _resolve_target_class(
                gtype, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                _add_typed_edge(
                    graph, qname, target_qname, "generic_type", 0.85, provenance="syntax_direct"
                )

        # Framework-isolated test annotation class-literal references (e.g. `@WebMvcTest(Foo.class)`)
        for ann_target in extract_spring_test_annotation_targets(cls, f_info.imports):
            for target_qname in _resolve_target_class(
                ann_target, f_info, by_qualified, by_package, by_simple
            ):
                imported_or_pkg_targets.add(target_qname)
                _add_typed_edge(
                    graph, qname, target_qname, "test_annotation", 0.95, provenance="syntax_direct"
                )

        # Pre-index supertype method (name, arity) for override edge detection
        super_method_sigs: dict[tuple[str, int], list[str]] = {}
        for sup_qname in resolved_supertypes:
            sup_cls = by_qualified.get(sup_qname)
            if sup_cls is None:
                continue
            for sm in sup_cls.methods:
                if not sm.is_constructor:
                    super_method_sigs.setdefault((sm.name, sm.parameters_count), []).append(sup_qname)

        # 4. Method signature types, overrides, instantiations, and calls
        field_type_lookup = dict(cls.field_type_map)
        for method in cls.methods:
            if not method.is_constructor:
                matched_supers = super_method_sigs.get((method.name, method.parameters_count), [])
                if matched_supers:
                    ov_prov = "syntax_direct" if method.is_override else "inferred_heuristic"
                    for sup_qname in matched_supers:
                        _add_typed_edge(graph, qname, sup_qname, "overrides", 0.95, provenance=ov_prov)

            for ptype in method.parameter_types:
                for tok in _split_type_tokens(ptype):
                    for target_qname in _resolve_target_class(
                        tok, f_info, by_qualified, by_package, by_simple
                    ):
                        imported_or_pkg_targets.add(target_qname)
                        _add_typed_edge(
                            graph, qname, target_qname, "param_type", 0.9, provenance="syntax_direct"
                        )

            for tok in _split_type_tokens(method.return_type):
                for target_qname in _resolve_target_class(
                    tok, f_info, by_qualified, by_package, by_simple
                ):
                    imported_or_pkg_targets.add(target_qname)
                    _add_typed_edge(
                        graph, qname, target_qname, "return_type", 0.85, provenance="syntax_direct"
                    )

            for ttype in method.thrown_types:
                for target_qname in _resolve_target_class(
                    ttype, f_info, by_qualified, by_package, by_simple
                ):
                    imported_or_pkg_targets.add(target_qname)
                    _add_typed_edge(
                        graph, qname, target_qname, "throws_type", 0.8, provenance="syntax_direct"
                    )

            # Genuine object creation (`new Foo()`) only — never signature/generic references.
            for tname in method.instantiated_types:
                for target_qname in _resolve_target_class(
                    tname, f_info, by_qualified, by_package, by_simple
                ):
                    imported_or_pkg_targets.add(target_qname)
                    _add_typed_edge(
                        graph, qname, target_qname, "instantiates", 0.9, provenance="syntax_direct"
                    )

            for gtype in method.generic_arg_types:
                for target_qname in _resolve_target_class(
                    gtype, f_info, by_qualified, by_package, by_simple
                ):
                    imported_or_pkg_targets.add(target_qname)
                    _add_typed_edge(
                        graph, qname, target_qname, "generic_type", 0.85, provenance="syntax_direct"
                    )

            # Pass 1: resolve explicit receivers (this, super, this.<field>, <Class>, <field>)
            # before Pass 2 so duplicate bare names emitted by the AST parser do not fall through
            # into heuristic matching against unrelated classes.
            resolved_method_names: set[str] = set()
            for call in method.calls:
                if "." not in call:
                    continue
                recv, mname = call.rsplit(".", 1)
                if recv == "this":
                    resolved_method_names.add(mname)
                    continue
                if recv == "super":
                    resolved_method_names.add(mname)
                    for sup_qname in resolved_supertypes:
                        _add_typed_edge(
                            graph, qname, sup_qname, "calls", 0.95, provenance="syntax_direct"
                        )
                    continue
                if recv.startswith("this."):
                    fname = recv[5:]
                    ftype = field_type_lookup.get(fname)
                    if ftype is not None:
                        resolved_method_names.add(mname)
                        for target_qname in _resolve_target_class(
                            ftype, f_info, by_qualified, by_package, by_simple
                        ):
                            _add_typed_edge(
                                graph, qname, target_qname, "calls", 0.95, provenance="syntax_direct"
                            )
                    continue

                resolved_recv = _resolve_target_class(
                    recv, f_info, by_qualified, by_package, by_simple
                )
                if resolved_recv:
                    resolved_method_names.add(mname)
                    for target_qname in resolved_recv:
                        _add_typed_edge(
                            graph, qname, target_qname, "calls", 0.95, provenance="syntax_direct"
                        )
                    continue

                ftype = field_type_lookup.get(recv)
                if ftype is not None:
                    resolved_method_names.add(mname)
                    for target_qname in _resolve_target_class(
                        ftype, f_info, by_qualified, by_package, by_simple
                    ):
                        _add_typed_edge(
                            graph, qname, target_qname, "calls", 0.95, provenance="syntax_direct"
                        )

            # Pass 2: heuristic fallback for unresolved bare method names only.
            for call in method.calls:
                if "." in call:
                    continue
                mname = call
                if (
                    mname in resolved_method_names
                    or mname in _GENERIC_METHOD_NAMES
                    or mname in own_method_names
                ):
                    continue
                for candidate in method_to_classes.get(mname, ()):
                    if candidate.qualified_name in imported_or_pkg_targets:
                        _add_typed_edge(
                            graph,
                            qname,
                            candidate.qualified_name,
                            "calls",
                            0.75,
                            provenance="inferred_heuristic",
                        )

    return graph


def compute_impact_distances(
    graph: nx.DiGraph,
    changed_classes: set[str] | list[str],
    max_hops: int = 4,
    include_wildcard_edges: bool = False,
    include_inferred_edges: bool = True,
) -> dict[str, int]:
    """Compute shortest reverse-dependency hop distance from changed_classes to impacted nodes.

    Distance 0 denotes a changed class itself; distance 1 denotes a class that
    directly depends on a changed class, etc. Package-wildcard-only edges are ignored
    by default to prevent spurious package-wide cliques.
    """
    distances: dict[str, int] = {}
    queue: deque[tuple[str, int]] = deque()

    for cls_name in changed_classes:
        if cls_name in graph and cls_name not in distances:
            distances[cls_name] = 0
            queue.append((cls_name, 0))

    while queue:
        current, dist = queue.popleft()
        if dist >= max_hops:
            continue
        # Do not traverse *through* test nodes into unrelated production classes.
        if dist > 0 and bool(graph.nodes[current].get("is_test_class")):
            continue
        for dependent in graph.predecessors(current):
            if dependent in distances:
                continue
            edge_data = graph[dependent][current]
            prov = edge_data.get("provenance", "syntax_direct")
            if prov == "package_wildcard" and not include_wildcard_edges:
                continue
            if prov == "inferred_heuristic" and not include_inferred_edges:
                continue
            distances[dependent] = dist + 1
            queue.append((dependent, dist + 1))

    return distances


def graph_stats(graph: nx.DiGraph) -> dict[str, int]:
    """Return summary metrics describing a built dependency graph."""
    test_nodes = sum(1 for _, data in graph.nodes(data=True) if data.get("is_test_class"))
    return {
        "num_nodes": graph.number_of_nodes(),
        "num_edges": graph.number_of_edges(),
        "num_test_classes": test_nodes,
        "num_prod_classes": graph.number_of_nodes() - test_nodes,
    }

