"""Java AST parsing and diff-to-method mapping powered by tree-sitter-java."""

from __future__ import annotations

import logging
from pathlib import Path

import tree_sitter
import tree_sitter_java

from repository_analyzer.models import (
    ChangedFile,
    ChangedMethodRecord,
    JavaClass,
    JavaFileInfo,
    JavaMethod,
)

logger = logging.getLogger(__name__)

_TEST_ANNOTATIONS = frozenset(
    {
        "Test",
        "ParameterizedTest",
        "RepeatedTest",
        "TestFactory",
        "TestTemplate",
        "org.junit.Test",
        "org.junit.jupiter.api.Test",
    }
)

_TYPE_DECLARATION_KINDS = {
    "class_declaration": "class",
    "interface_declaration": "interface",
    "enum_declaration": "enum",
    "record_declaration": "record",
}

_BRANCH_NODE_TYPES = frozenset(
    {
        "if_statement",
        "for_statement",
        "enhanced_for_statement",
        "while_statement",
        "do_statement",
        "switch_block_statement_group",
        "switch_rule",
        "catch_clause",
        "ternary_expression",
    }
)


def _node_text(source: bytes, node: tree_sitter.Node | None) -> str:
    """Decode UTF-8 slice corresponding to a tree-sitter AST node."""
    if node is None:
        return ""
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _extract_annotations(source: bytes, method_node: tree_sitter.Node) -> tuple[str, ...]:
    """Collect annotation names attached to a method/constructor modifiers node."""
    annotations: list[str] = []
    for child in method_node.children:
        if child.type != "modifiers":
            continue
        for mod in child.children:
            if mod.type in ("marker_annotation", "annotation"):
                name_node = mod.child_by_field_name("name")
                text = _node_text(source, name_node)
                if text:
                    annotations.append(text)
    return tuple(annotations)


_PRIMITIVE_TYPES = frozenset(
    {"boolean", "byte", "short", "int", "long", "float", "double", "char", "void"}
)


def _count_parameters(method_node: tree_sitter.Node) -> int:
    """Count declared formal parameters on a method or constructor."""
    params = method_node.child_by_field_name("parameters")
    if params is None:
        return 0
    return sum(
        1 for child in params.children if child.type in ("formal_parameter", "spread_parameter")
    )


def _extract_referenced_types_from_type_node(
    source: bytes,
    type_node: tree_sitter.Node | None,
) -> tuple[str, ...]:
    """Extract non-primitive Java type names (including generic arguments) from a type AST node."""
    if type_node is None:
        return ()
    found: list[str] = []
    seen: set[str] = set()
    stack = [type_node]
    while stack:
        cur = stack.pop()
        if cur.type in ("type_identifier", "scoped_type_identifier"):
            raw_t = _node_text(source, cur).split("<", 1)[0].strip()
            if raw_t and raw_t not in _PRIMITIVE_TYPES and raw_t not in seen:
                seen.add(raw_t)
                found.append(raw_t)
            # Do not descend into scoped_type_identifier pieces (already captured full name)
            if cur.type == "scoped_type_identifier":
                continue
        stack.extend(reversed(cur.children))
    return tuple(found)


def _normalize_param_type_text(source: bytes, param_node: tree_sitter.Node) -> str:
    """Extract compact normalized parameter type string for overload disambiguation."""
    type_node = param_node.child_by_field_name("type")
    if type_node is None:
        for child in param_node.children:
            if child.is_named and child.type not in ("modifiers", "identifier", "dimensions"):
                type_node = child
                break
    text = _node_text(source, type_node).replace(" ", "").replace("\n", "")
    # Include varargs ellipsis (`...`) when spread_parameter
    if param_node.type == "spread_parameter":
        text = text.rstrip(".") + "..."
    return text or "?"


def _extract_method_signature_info(
    source: bytes,
    method_node: tree_sitter.Node,
    method_name: str,
) -> tuple[tuple[str, ...], str | None, tuple[str, ...], str]:
    """Extract parameter types, return type, thrown types, and overload signature string."""
    param_types: list[str] = []
    params_node = method_node.child_by_field_name("parameters")
    if params_node is not None:
        for child in params_node.children:
            if child.type in ("formal_parameter", "spread_parameter"):
                param_types.append(_normalize_param_type_text(source, child))

    return_type_node = method_node.child_by_field_name("type")
    return_type = _node_text(source, return_type_node).strip() if return_type_node is not None else None

    thrown_types: list[str] = []
    seen_thrown: set[str] = set()
    for child in method_node.children:
        if child.type == "throws":
            for t_name in _extract_referenced_types_from_type_node(source, child):
                if t_name not in seen_thrown:
                    seen_thrown.add(t_name)
                    thrown_types.append(t_name)

    signature = f"{method_name}({','.join(param_types)})"
    return tuple(param_types), return_type, tuple(thrown_types), signature


def _extract_primary_type_name(
    source: bytes,
    type_node: tree_sitter.Node | None,
) -> str | None:
    """Extract the outer declared non-primitive, non-array type name from a type AST node."""
    if type_node is None or type_node.type == "array_type":
        return None
    cur = type_node
    if cur.type == "generic_type":
        for child in cur.children:
            if child.type in ("type_identifier", "scoped_type_identifier"):
                cur = child
                break
        else:
            return None
    if cur.type in ("type_identifier", "scoped_type_identifier"):
        name = _node_text(source, cur).split("<", 1)[0].strip()
        if name and name not in _PRIMITIVE_TYPES:
            return name
    return None


def _extract_generic_arg_types_from_node(
    source: bytes,
    root_node: tree_sitter.Node | None,
) -> tuple[str, ...]:
    """Extract non-primitive type names appearing strictly inside `type_arguments` nodes."""
    if root_node is None:
        return ()
    found: list[str] = []
    seen: set[str] = set()
    stack: list[tuple[tree_sitter.Node, bool]] = [(root_node, False)]
    while stack:
        cur, in_args = stack.pop()
        next_in_args = in_args or (cur.type == "type_arguments")
        if in_args and cur.type in ("type_identifier", "scoped_type_identifier"):
            raw_t = _node_text(source, cur).split("<", 1)[0].strip()
            if raw_t and raw_t not in _PRIMITIVE_TYPES and raw_t not in seen:
                seen.add(raw_t)
                found.append(raw_t)
            if cur.type == "scoped_type_identifier":
                continue
        for child in reversed(cur.children):
            stack.append((child, next_in_args))
    return tuple(found)


def _extract_field_info(
    source: bytes,
    body_node: tree_sitter.Node | None,
) -> tuple[tuple[str, ...], tuple[tuple[str, str], ...], tuple[str, ...]]:
    """Extract field type tokens, `(field_name, primary_type)` bindings, and generic args."""
    if body_node is None:
        return (), (), ()
    types: list[str] = []
    seen_types: set[str] = set()
    bindings: list[tuple[str, str]] = []
    seen_names: set[str] = set()
    generic_args: list[str] = []
    seen_generics: set[str] = set()
    for member in body_node.children:
        if member.type != "field_declaration":
            continue
        type_node = member.child_by_field_name("type")
        for tname in _extract_referenced_types_from_type_node(source, type_node):
            if tname not in seen_types:
                seen_types.add(tname)
                types.append(tname)
        for gname in _extract_generic_arg_types_from_node(source, type_node):
            if gname not in seen_generics:
                seen_generics.add(gname)
                generic_args.append(gname)
        primary_type = _extract_primary_type_name(source, type_node)
        if primary_type is None:
            continue
        for child in member.children:
            if child.type == "variable_declarator":
                name_node = child.child_by_field_name("name")
                fname = _node_text(source, name_node).strip()
                if fname and fname not in seen_names:
                    seen_names.add(fname)
                    bindings.append((fname, primary_type))
    return tuple(types), tuple(bindings), tuple(generic_args)


def _format_call_target(obj_text: str, call_name: str) -> str:
    """Preserve simple, `this.<field>`, `this`, and `super` receivers on method calls."""
    cleaned = obj_text.strip()
    if not cleaned:
        return call_name
    if cleaned in ("this", "super") or cleaned.isidentifier():
        return f"{cleaned}.{call_name}"
    if cleaned.startswith("this."):
        member = cleaned[5:].strip()
        if member.isidentifier():
            return f"this.{member}.{call_name}"
    return call_name


def _analyze_method_body(
    source: bytes,
    body_node: tree_sitter.Node | None,
) -> tuple[int, tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Compute cyclomatic complexity proxy, calls, genuine `new` instantiations, and generic args."""
    if body_node is None:
        return 1, (), (), ()

    complexity = 1
    calls: list[str] = []
    seen_calls: set[str] = set()
    instantiated_types: list[str] = []
    seen_instantiated: set[str] = set()
    generic_args: list[str] = []
    seen_generics: set[str] = set()

    stack = [body_node]
    while stack:
        node = stack.pop()
        ntype = node.type

        if ntype in _BRANCH_NODE_TYPES:
            complexity += 1
        elif ntype == "binary_expression":
            for child in node.children:
                if not child.is_named and _node_text(source, child) in ("&&", "||"):
                    complexity += 1
                    break
        elif ntype == "method_invocation":
            name_node = node.child_by_field_name("name")
            call_name = _node_text(source, name_node)
            obj_node = node.child_by_field_name("object")
            obj_text = _node_text(source, obj_node) if obj_node is not None else ""
            if call_name:
                target = _format_call_target(obj_text, call_name)
                if target not in seen_calls:
                    seen_calls.add(target)
                    calls.append(target)
                if call_name not in seen_calls:
                    seen_calls.add(call_name)
                    calls.append(call_name)
        elif ntype == "object_creation_expression":
            type_node = node.child_by_field_name("type")
            tname = _node_text(source, type_node).split("<", 1)[0].strip()
            if tname and tname not in seen_instantiated:
                seen_instantiated.add(tname)
                instantiated_types.append(tname)
        elif ntype == "type_arguments":
            for gname in _extract_generic_arg_types_from_node(source, node):
                if gname not in seen_generics:
                    seen_generics.add(gname)
                    generic_args.append(gname)

        stack.extend(reversed(node.children))

    return complexity, tuple(calls), tuple(instantiated_types), tuple(generic_args)


def _collect_annotation_literals(
    source: bytes,
    ann_node: tree_sitter.Node,
    root_ann_name: str,
    prefix: str,
    out: list[tuple[str, str, str]],
) -> None:
    """Recursively record `(root_ann_name, attr_path, type_name)` for `Foo.class` literals."""
    arg_list = ann_node.child_by_field_name("arguments")
    if arg_list is None:
        return

    def _visit_value(val_node: tree_sitter.Node, attr_path: str) -> None:
        ntype = val_node.type
        if ntype == "class_literal":
            type_node = None
            for ch in val_node.children:
                if ch.is_named and ch.type in ("type_identifier", "scoped_type_identifier", "generic_type"):
                    type_node = ch
                    break
            tname = _node_text(source, type_node).split("<", 1)[0].strip() if type_node is not None else ""
            if tname and tname not in _PRIMITIVE_TYPES:
                out.append((root_ann_name, attr_path, tname))
        elif ntype == "element_value_array_initializer":
            for ch in val_node.children:
                if ch.is_named:
                    _visit_value(ch, attr_path)
        elif ntype in ("annotation", "marker_annotation"):
            nested_name = _node_text(source, val_node.child_by_field_name("name")).strip()
            nested_prefix = f"{attr_path}.{nested_name}" if attr_path else nested_name
            _collect_annotation_literals(source, val_node, root_ann_name, nested_prefix, out)

    for child in arg_list.children:
        if not child.is_named:
            continue
        if child.type == "element_value_pair":
            key = _node_text(source, child.child_by_field_name("key")).strip()
            val = child.child_by_field_name("value")
            if val is not None:
                sub_path = f"{prefix}.{key}" if prefix else key
                _visit_value(val, sub_path)
        else:
            _visit_value(child, prefix)


def _extract_class_annotations_and_literals(
    source: bytes,
    class_node: tree_sitter.Node,
) -> tuple[tuple[str, ...], tuple[tuple[str, str, str], ...]]:
    """Extract framework-agnostic class annotations and compile-time class-literal references."""
    annotations: list[str] = []
    literals: list[tuple[str, str, str]] = []
    seen_lits: set[tuple[str, str, str]] = set()
    for child in class_node.children:
        if child.type != "modifiers":
            continue
        for mod in child.children:
            if mod.type in ("marker_annotation", "annotation"):
                ann_name = _node_text(source, mod.child_by_field_name("name")).strip()
                if ann_name:
                    annotations.append(ann_name)
                    raw_lits: list[tuple[str, str, str]] = []
                    _collect_annotation_literals(source, mod, ann_name, "", raw_lits)
                    for item in raw_lits:
                        if item not in seen_lits:
                            seen_lits.add(item)
                            literals.append(item)
    return tuple(annotations), tuple(literals)


def _extract_extended_interfaces(
    source: bytes,
    class_node: tree_sitter.Node,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Extract parent interface names and generic type args from `extends_interfaces`."""
    extended: list[str] = []
    seen_ext: set[str] = set()
    generic_args: list[str] = []
    seen_gen: set[str] = set()
    for child in class_node.children:
        if child.type != "extends_interfaces":
            continue
        for sub in child.children:
            if sub.type == "type_list":
                for tchild in sub.children:
                    if tchild.is_named:
                        base_name = _node_text(source, tchild).split("<", 1)[0].strip()
                        if base_name and base_name not in seen_ext:
                            seen_ext.add(base_name)
                            extended.append(base_name)
        for gname in _extract_generic_arg_types_from_node(source, child):
            if gname not in seen_gen:
                seen_gen.add(gname)
                generic_args.append(gname)
    return tuple(extended), tuple(generic_args)


def _extract_superclass_and_interfaces(
    source: bytes,
    class_node: tree_sitter.Node,
) -> tuple[str | None, tuple[str, ...]]:
    """Extract superclass and implemented interface names from a type declaration."""
    superclass: str | None = None
    interfaces: list[str] = []

    super_node = class_node.child_by_field_name("superclass")
    if super_node is not None:
        for child in super_node.children:
            if child.is_named:
                superclass = _node_text(source, child).split("<", 1)[0].strip()
                break

    iface_node = class_node.child_by_field_name("interfaces")
    if iface_node is not None:
        for child in iface_node.children:
            if child.type == "type_list":
                for tchild in child.children:
                    if tchild.is_named:
                        interfaces.append(_node_text(source, tchild).split("<", 1)[0].strip())

    return superclass, tuple(interfaces)


def _classify_source_root(file_path: str) -> str:
    """Classify normalized Java file path into `'test'`, `'main'`, or `'unknown'` source root."""
    parts = [p.lower() for p in file_path.replace("\\", "/").split("/") if p]
    for i in range(len(parts) - 1):
        if parts[i] == "src":
            nxt = parts[i + 1]
            if nxt in ("test", "integrationtest", "integration-test"):
                return "test"
            if nxt == "main":
                return "main"
    return "unknown"


class JavaAstParser:
    """Thread-safe wrapper around tree-sitter-java for extracting Java file metadata."""

    def __init__(self) -> None:
        self._language = tree_sitter.Language(tree_sitter_java.language())

    def parse_source(self, source: str | bytes, file_path: str = "<memory>") -> JavaFileInfo:
        """Parse Java source text/bytes into structured package, import, class, and method info."""
        raw = source.encode("utf-8") if isinstance(source, str) else source
        parser = tree_sitter.Parser(self._language)
        tree = parser.parse(raw)
        root = tree.root_node

        package = ""
        imports: list[str] = []
        classes: list[JavaClass] = []

        source_root = _classify_source_root(file_path)
        for child in root.children:
            if child.type == "package_declaration":
                for sub in child.children:
                    if sub.is_named:
                        package = _node_text(raw, sub)
                        break
            elif child.type == "import_declaration":
                text = _node_text(raw, child).strip().rstrip(";").strip()
                if text.startswith("import "):
                    text = text[len("import ") :].strip()
                if text.startswith("static "):
                    text = text[len("static ") :].strip()
                if text:
                    imports.append(text)
            elif child.type in _TYPE_DECLARATION_KINDS:
                self._collect_type_declarations(
                    raw, child, package, [], classes, source_root=source_root
                )

        return JavaFileInfo(
            file_path=file_path.replace("\\", "/"),
            package=package,
            imports=tuple(imports),
            classes=tuple(classes),
            has_parse_errors=root.has_error,
        )

    def _collect_type_declarations(
        self,
        raw: bytes,
        node: tree_sitter.Node,
        package: str,
        outer_names: list[str],
        out_classes: list[JavaClass],
        source_root: str = "unknown",
    ) -> None:
        """Recursively collect top-level and nested classes/interfaces/enums/records."""
        kind = _TYPE_DECLARATION_KINDS[node.type]
        name_node = node.child_by_field_name("name")
        simple_name = _node_text(raw, name_node) or "<anonymous>"
        class_chain = [*outer_names, simple_name]
        dotted_class = ".".join(class_chain)
        qualified_class = f"{package}.{dotted_class}" if package else dotted_class
        superclass, interfaces = _extract_superclass_and_interfaces(raw, node)
        extended_interfaces, ext_generic_args = _extract_extended_interfaces(raw, node)
        cls_annotations, cls_ann_literals = _extract_class_annotations_and_literals(raw, node)

        body = node.child_by_field_name("body")
        methods: list[JavaMethod] = []
        field_types, field_type_map, field_generic_args = _extract_field_info(raw, body)
        cls_generic_args: list[str] = list(field_generic_args)
        seen_cls_generics = set(cls_generic_args)
        for gname in ext_generic_args:
            if gname not in seen_cls_generics:
                seen_cls_generics.add(gname)
                cls_generic_args.append(gname)
        for header_node in (node.child_by_field_name("superclass"), node.child_by_field_name("interfaces")):
            for gname in _extract_generic_arg_types_from_node(raw, header_node):
                if gname not in seen_cls_generics:
                    seen_cls_generics.add(gname)
                    cls_generic_args.append(gname)

        if body is not None:
            for member in body.children:
                if member.type in ("method_declaration", "constructor_declaration"):
                    m_name_node = member.child_by_field_name("name")
                    method_name = _node_text(raw, m_name_node) or simple_name
                    annotations = _extract_annotations(raw, member)
                    is_ctor = member.type == "constructor_declaration"
                    is_override = any(ann.split(".")[-1] == "Override" for ann in annotations)
                    is_junit3_test = (
                        superclass is not None
                        and superclass.endswith("TestCase")
                        and method_name.startswith("test")
                    )
                    is_test = any(
                        ann.split(".")[-1] in _TEST_ANNOTATIONS for ann in annotations
                    ) or is_junit3_test
                    param_types, ret_type, thrown_types, sig = _extract_method_signature_info(
                        raw, member, method_name
                    )
                    complexity, calls, body_inst_types, body_generic_args = _analyze_method_body(
                        raw, member.child_by_field_name("body")
                    )
                    # Keep `referenced_types` combining body `new` + signature types for backwards compatibility
                    combined_refs: list[str] = list(body_inst_types)
                    seen_refs = set(combined_refs)
                    method_generics: list[str] = list(body_generic_args)
                    seen_m_generics = set(method_generics)
                    params_node = member.child_by_field_name("parameters")
                    for extra_node in (params_node, member.child_by_field_name("type")):
                        if extra_node is None:
                            continue
                        for tname in _extract_referenced_types_from_type_node(raw, extra_node):
                            if tname not in seen_refs:
                                seen_refs.add(tname)
                                combined_refs.append(tname)
                        for gname in _extract_generic_arg_types_from_node(raw, extra_node):
                            if gname not in seen_m_generics:
                                seen_m_generics.add(gname)
                                method_generics.append(gname)
                    for tname in thrown_types:
                        if tname not in seen_refs:
                            seen_refs.add(tname)
                            combined_refs.append(tname)

                    methods.append(
                        JavaMethod(
                            name=method_name,
                            class_name=dotted_class,
                            qualified_name=f"{qualified_class}.{method_name}",
                            start_line=member.start_point.row + 1,
                            end_line=member.end_point.row + 1,
                            is_constructor=is_ctor,
                            is_test=is_test,
                            annotations=annotations,
                            parameters_count=_count_parameters(member),
                            cyclomatic_complexity=complexity,
                            calls=calls,
                            referenced_types=tuple(combined_refs),
                            instantiated_types=body_inst_types,
                            generic_arg_types=tuple(method_generics),
                            parameter_types=param_types,
                            return_type=ret_type,
                            thrown_types=thrown_types,
                            is_override=is_override,
                            signature=sig,
                        )
                    )
                elif member.type in _TYPE_DECLARATION_KINDS:
                    self._collect_type_declarations(
                        raw, member, package, class_chain, out_classes, source_root=source_root
                    )

        has_test_evidence = any(m.is_test for m in methods) or (
            superclass is not None and superclass.endswith("TestCase")
        )
        if source_root == "test":
            is_test_class = True
        elif source_root == "main":
            # Do not mark production classes under `src/main/` as tests merely by name suffix.
            is_test_class = has_test_evidence
        else:
            # Explicit fallback when source-root layout is unknown/non-standard.
            is_test_class = has_test_evidence or simple_name.endswith(
                ("Test", "Tests", "TestCase", "IT")
            )
        out_classes.append(
            JavaClass(
                name=dotted_class,
                qualified_name=qualified_class,
                package=package,
                kind=kind,
                start_line=node.start_point.row + 1,
                end_line=node.end_point.row + 1,
                superclass=superclass,
                interfaces=interfaces,
                extended_interfaces=extended_interfaces,
                is_test_class=is_test_class,
                methods=tuple(methods),
                field_types=field_types,
                field_type_map=field_type_map,
                generic_arg_types=tuple(cls_generic_args),
                annotations=cls_annotations,
                annotation_class_literals=cls_ann_literals,
            )
        )


_DEFAULT_PARSER = JavaAstParser()


def parse_java_source(source: str | bytes, file_path: str = "<memory>") -> JavaFileInfo:
    """Parse Java source code string/bytes using the shared tree-sitter-java parser."""
    return _DEFAULT_PARSER.parse_source(source, file_path=file_path)


def parse_java_file(file_path: str | Path) -> JavaFileInfo:
    """Read and parse a Java source file from disk."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Java file does not exist: {path}")
    return _DEFAULT_PARSER.parse_source(path.read_bytes(), file_path=str(path))


def _ranges_overlap(r1: tuple[int, int], r2: tuple[int, int]) -> bool:
    """Return True if inclusive line intervals r1 and r2 intersect."""
    return r1[0] <= r2[1] and r2[0] <= r1[1]


def map_diff_to_methods(
    changed_files: list[ChangedFile],
    head_files: dict[str, JavaFileInfo],
    base_files: dict[str, JavaFileInfo] | None = None,
) -> list[ChangedMethodRecord]:
    """Map changed file hunks to enclosing Java methods and constructors.

    Args:
        changed_files: Extracted diff entries.
        head_files: Mapping from normalized repo path to parsed post-change JavaFileInfo.
        base_files: Optional mapping from normalized repo path to parsed pre-change JavaFileInfo
            (used to attribute deleted methods or pure-deletion hunks).
    """
    records: list[ChangedMethodRecord] = []
    seen_keys: set[tuple[str, str, str]] = set()
    base_map = base_files or {}

    for cf in changed_files:
        if not cf.is_java:
            continue

        head_info = head_files.get(cf.path)
        base_key = cf.old_path or cf.path
        base_info = base_map.get(base_key)

        if cf.change_type == "A" and head_info is not None:
            for cls in head_info.classes:
                for method in cls.methods:
                    key = (cf.path, method.signature_key, "added")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        records.append(
                            ChangedMethodRecord(
                                file_path=cf.path,
                                qualified_name=method.qualified_name,
                                class_name=cls.name,
                                method_name=method.name,
                                change_reason="added",
                                overlapping_added_lines=method.end_line - method.start_line + 1,
                                overlapping_deleted_lines=0,
                                cyclomatic_complexity=method.cyclomatic_complexity,
                                signature=method.signature,
                            )
                        )
            continue

        if cf.change_type == "D" and base_info is not None:
            for cls in base_info.classes:
                for method in cls.methods:
                    key = (cf.path, method.signature_key, "deleted")
                    if key not in seen_keys:
                        seen_keys.add(key)
                        records.append(
                            ChangedMethodRecord(
                                file_path=cf.path,
                                qualified_name=method.qualified_name,
                                class_name=cls.name,
                                method_name=method.name,
                                change_reason="deleted",
                                overlapping_added_lines=0,
                                overlapping_deleted_lines=method.end_line - method.start_line + 1,
                                cyclomatic_complexity=method.cyclomatic_complexity,
                                signature=method.signature,
                            )
                        )
            continue

        # Modified or renamed file: match hunks against head AST first, fallback to base AST for deletions
        head_matched_keys: set[str] = set()
        if head_info is not None:
            for cls in head_info.classes:
                for method in cls.methods:
                    m_range = (method.start_line, method.end_line)
                    adds = 0
                    dels = 0
                    matched = False
                    for hunk in cf.hunks:
                        new_r = hunk.new_line_range
                        if new_r is not None and _ranges_overlap(m_range, new_r):
                            matched = True
                            adds += len(hunk.added_lines)
                            dels += len(hunk.deleted_lines)
                        elif new_r is None and method.start_line <= hunk.new_start <= method.end_line:
                            # Pure deletion whose insertion anchor sits inside the method body
                            matched = True
                            dels += len(hunk.deleted_lines)
                    if matched:
                        head_matched_keys.add(method.signature_key)
                        key = (cf.path, method.signature_key, "modified")
                        if key not in seen_keys:
                            seen_keys.add(key)
                            records.append(
                                ChangedMethodRecord(
                                    file_path=cf.path,
                                    qualified_name=method.qualified_name,
                                    class_name=cls.name,
                                    method_name=method.name,
                                    change_reason="modified",
                                    overlapping_added_lines=adds,
                                    overlapping_deleted_lines=dels,
                                    cyclomatic_complexity=method.cyclomatic_complexity,
                                    signature=method.signature,
                                )
                            )

        if base_info is not None:
            for cls in base_info.classes:
                for method in cls.methods:
                    if method.signature_key in head_matched_keys:
                        continue
                    # Check if method overload was removed completely in head
                    still_exists = head_info is not None and any(
                        hm.signature_key == method.signature_key
                        for hc in head_info.classes
                        for hm in hc.methods
                    )
                    if still_exists:
                        continue
                    m_range = (method.start_line, method.end_line)
                    for hunk in cf.hunks:
                        old_r = hunk.old_line_range
                        if old_r is not None and _ranges_overlap(m_range, old_r):
                            key = (cf.path, method.signature_key, "deleted")
                            if key not in seen_keys:
                                seen_keys.add(key)
                                records.append(
                                    ChangedMethodRecord(
                                        file_path=cf.path,
                                        qualified_name=method.qualified_name,
                                        class_name=cls.name,
                                        method_name=method.name,
                                        change_reason="deleted",
                                        overlapping_added_lines=0,
                                        overlapping_deleted_lines=len(hunk.deleted_lines),
                                        cyclomatic_complexity=method.cyclomatic_complexity,
                                        signature=method.signature,
                                    )
                                )
                            break

    return records

