"""Two-tier static & coverage-aware Java test discovery and change mapping (Decision D-002)."""

from __future__ import annotations

import logging
from pathlib import Path
import xml.etree.ElementTree as ET

from git import Repo

from repository_analyzer.ast_parser import map_diff_to_methods, parse_java_source
from repository_analyzer.dependency_graph import build_dependency_graph, compute_impact_distances
from repository_analyzer.git_diff import extract_commit_diff, extract_ref_diff
from repository_analyzer.models import (
    ChangedFile,
    ChangedMethodRecord,
    JavaFileInfo,
    TestCaseRecord,
    TestRelevanceScore,
)

logger = logging.getLogger(__name__)


def parse_surefire_xml(xml_path: str | Path) -> dict[tuple[str, str], dict[str, object]]:
    """Parse a JUnit/Maven Surefire TEST-*.xml report for test durations and statuses.

    Returns a mapping `(classname, method_name) -> {"duration_seconds": float, "status": str}`.
    """
    path = Path(xml_path)
    if not path.exists():
        raise FileNotFoundError(f"Surefire XML report does not exist: {path}")

    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed Surefire XML at {path}: {exc}") from exc

    root = tree.getroot()
    results: dict[tuple[str, str], dict[str, object]] = {}

    for tc in root.findall(".//testcase"):
        classname = (tc.attrib.get("classname") or "").strip().replace("$", ".")
        name = (tc.attrib.get("name") or "").strip()
        if not classname or not name:
            continue
        # Strip JUnit5 parameter suffixes like testAdd(int, int)[1]
        base_method = name.split("(", 1)[0].split("[", 1)[0].strip()
        try:
            duration = float(tc.attrib.get("time", "0") or 0.0)
        except ValueError:
            duration = 0.0

        if tc.find("failure") is not None:
            status = "failed"
        elif tc.find("error") is not None:
            status = "error"
        elif tc.find("skipped") is not None:
            status = "skipped"
        else:
            status = "passed"

        results[(classname, base_method)] = {
            "duration_seconds": max(duration, 0.0),
            "status": status,
        }

    return results


def parse_surefire_dir(reports_dir: str | Path) -> dict[tuple[str, str], dict[str, object]]:
    """Parse all TEST-*.xml reports inside a Surefire/Gradle test-results directory."""
    directory = Path(reports_dir)
    if not directory.exists():
        raise FileNotFoundError(f"Surefire reports directory does not exist: {directory}")

    merged: dict[tuple[str, str], dict[str, object]] = {}
    for xml_file in sorted(directory.rglob("TEST-*.xml")):
        merged.update(parse_surefire_xml(xml_file))
    return merged


def parse_jacoco_xml(xml_path: str | Path) -> dict[str, object]:
    """Parse a JaCoCo XML coverage report for covered classes, methods, and source lines.

    Note: Standard aggregate `jacoco.xml` summarizes coverage across the executed suite
    rather than per-individual test; use per-test maps when available for granular attribution.
    """
    path = Path(xml_path)
    if not path.exists():
        raise FileNotFoundError(f"JaCoCo XML report does not exist: {path}")

    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed JaCoCo XML at {path}: {exc}") from exc

    root = tree.getroot()
    covered_classes: set[str] = set()
    covered_methods: set[str] = set()
    covered_lines: dict[str, set[int]] = {}

    for pkg in root.findall(".//package"):
        pkg_name = (pkg.attrib.get("name") or "").replace("/", ".")
        for cls in pkg.findall("./class"):
            raw_cls_name = (cls.attrib.get("name") or "").replace("/", ".").replace("$", ".")
            q_cls = (
                raw_cls_name
                if "." in raw_cls_name
                else (f"{pkg_name}.{raw_cls_name}" if pkg_name else raw_cls_name)
            )
            cls_cov = False
            for method in cls.findall("./method"):
                mname = method.attrib.get("name") or ""
                for counter in method.findall("./counter"):
                    if counter.attrib.get("type") in ("LINE", "INSTRUCTION", "METHOD"):
                        if int(counter.attrib.get("covered", "0")) > 0:
                            covered_methods.add(f"{q_cls}.{mname}")
                            cls_cov = True
            if cls_cov:
                covered_classes.add(q_cls)

        for src in pkg.findall("./sourcefile"):
            src_name = src.attrib.get("name") or ""
            rel_key = f"{pkg_name.replace('.', '/')}/{src_name}" if pkg_name else src_name
            lines_set = covered_lines.setdefault(rel_key, set())
            for line_el in src.findall("./line"):
                if int(line_el.attrib.get("ci", "0")) > 0:
                    lines_set.add(int(line_el.attrib["nr"]))

    return {
        "covered_classes": covered_classes,
        "covered_methods": covered_methods,
        "covered_lines": covered_lines,
    }


def _is_test_path(file_path: str) -> bool:
    """Return True if path matches common Java test directory/file naming conventions."""
    norm = file_path.replace("\\", "/")
    return (
        "/src/test/" in f"/{norm}"
        or norm.endswith(("Test.java", "Tests.java", "TestCase.java", "IT.java"))
    )


def discover_tests(
    parsed_files: list[JavaFileInfo],
    surefire_stats: dict[tuple[str, str], dict[str, object]] | None = None,
) -> list[TestCaseRecord]:
    """Extract test method records from parsed Java files, enriched with optional Surefire logs."""
    stats = surefire_stats or {}
    tests: list[TestCaseRecord] = []

    for f_info in parsed_files:
        in_test_file = _is_test_path(f_info.file_path)
        for cls in f_info.classes:
            for method in cls.methods:
                if method.is_constructor:
                    continue
                is_named_test = (
                    (cls.is_test_class or in_test_file)
                    and method.name.startswith("test")
                )
                if not (method.is_test or is_named_test):
                    continue

                exec_info = stats.get((cls.qualified_name, method.name)) or stats.get(
                    (cls.name, method.name)
                )
                tests.append(
                    TestCaseRecord(
                        qualified_name=method.qualified_name,
                        file_path=f_info.file_path,
                        class_name=cls.qualified_name,
                        method_name=method.name,
                        package=cls.package,
                        is_test_annotation=method.is_test,
                        duration_seconds=(
                            float(exec_info["duration_seconds"]) if exec_info else None
                        ),
                        status=str(exec_info["status"]) if exec_info else None,
                        calls=method.calls,
                        referenced_types=method.referenced_types,
                    )
                )

    return tests


def map_tests_to_change(
    tests: list[TestCaseRecord],
    changed_files: list[ChangedFile],
    changed_methods: list[ChangedMethodRecord],
    dependency_graph,
    per_test_coverage: dict[str, set[str]] | None = None,
    aggregate_jacoco: dict[str, object] | None = None,
) -> list[TestRelevanceScore]:
    """Score and rank candidate tests by static and optional coverage relevance to a change."""
    changed_class_names: set[str] = {cm.qualified_name.rsplit(".", 1)[0] for cm in changed_methods}
    for cf in changed_files:
        if cf.is_java:
            stem = Path(cf.path).stem
            for node, data in dependency_graph.nodes(data=True):
                if data.get("simple_name") == stem or data.get("file_path", "").endswith(cf.path):
                    changed_class_names.add(node)

    changed_method_by_simple: dict[str, list[ChangedMethodRecord]] = {}
    for cm in changed_methods:
        changed_method_by_simple.setdefault(cm.method_name, []).append(cm)

    impact_distances = compute_impact_distances(dependency_graph, changed_class_names, max_hops=4)
    coverage_available = (per_test_coverage is not None) or (aggregate_jacoco is not None)

    agg_cov_classes: set[str] = set()
    agg_cov_methods: set[str] = set()
    if aggregate_jacoco is not None:
        agg_cov_classes = set(aggregate_jacoco.get("covered_classes", ()))  # type: ignore[arg-type]
        agg_cov_methods = set(aggregate_jacoco.get("covered_methods", ()))  # type: ignore[arg-type]

    scores: list[TestRelevanceScore] = []
    for test in tests:
        reasons: list[str] = []
        matched_methods: list[str] = []
        matched_classes: set[str] = set()

        dist = impact_distances.get(test.class_name)
        graph_score = 1.0 / (1.0 + dist) if dist is not None else 0.0
        if dist is not None:
            if dist == 0:
                matched_classes.add(test.class_name)
                reasons.append(f"Test belongs directly to modified class {test.class_name}")
            else:
                reasons.append(f"Dependency graph distance: {dist} hop(s) from changed class")

        call_overlap_score = 0.0
        call_simple_names = {c.split(".")[-1] for c in test.calls}
        for mname, cms in changed_method_by_simple.items():
            if mname in call_simple_names:
                for cm in cms:
                    cm_cls = cm.qualified_name.rsplit(".", 1)[0]
                    cm_simple = cm_cls.rsplit(".", 1)[-1]
                    if (
                        dist is not None
                        or cm_simple in test.referenced_types
                        or any(c.startswith(f"{cm_simple}.") for c in test.calls)
                    ):
                        matched_methods.append(cm.qualified_name)
                        matched_classes.add(cm_cls)
                        reasons.append(f"Calls changed method {cm.qualified_name}")

        if matched_methods:
            call_overlap_score = min(1.0, 0.7 + 0.1 * len(matched_methods))

        mirror_score = 0.0
        for cls_qname in changed_class_names:
            cls_simple = cls_qname.rsplit(".", 1)[-1]
            cls_pkg = cls_qname.rsplit(".", 1)[0] if "." in cls_qname else ""
            if (
                test.class_name.rsplit(".", 1)[-1]
                in {f"{cls_simple}Test", f"{cls_simple}Tests", f"{cls_simple}IT"}
                and test.package == cls_pkg
            ):
                mirror_score = 0.65
                matched_classes.add(cls_qname)
                reasons.append(f"Matches naming/package convention for {cls_qname}")
                break

        static_score = min(1.0, max(call_overlap_score, 0.75 * graph_score, mirror_score))

        jacoco_score: float | None = None
        if per_test_coverage is not None:
            covered_items = per_test_coverage.get(test.qualified_name) or per_test_coverage.get(
                test.class_name, set()
            )
            hit_methods = [
                cm.qualified_name for cm in changed_methods if cm.qualified_name in covered_items
            ]
            hit_classes = [c for c in changed_class_names if c in covered_items]
            if hit_methods:
                jacoco_score = 1.0
                for hm in hit_methods:
                    if hm not in matched_methods:
                        matched_methods.append(hm)
                reasons.append("Per-test coverage directly hits changed method(s)")
            elif hit_classes:
                jacoco_score = 0.8
                matched_classes.update(hit_classes)
                reasons.append("Per-test coverage hits changed class(es)")
            else:
                jacoco_score = 0.0
        elif aggregate_jacoco is not None:
            suite_hit = any(cm.qualified_name in agg_cov_methods for cm in changed_methods) or bool(
                changed_class_names & agg_cov_classes
            )
            if suite_hit and static_score > 0.0:
                jacoco_score = 0.5
                reasons.append("Aggregate JaCoCo confirms modified code is covered by suite")
            else:
                jacoco_score = 0.0

        if per_test_coverage is not None and jacoco_score is not None:
            relevance_score = round(0.45 * static_score + 0.55 * jacoco_score, 4)
        elif jacoco_score is not None:
            relevance_score = round(min(1.0, static_score + 0.15 * jacoco_score), 4)
        else:
            relevance_score = round(static_score, 4)

        scores.append(
            TestRelevanceScore(
                test_name=test.qualified_name,
                file_path=test.file_path,
                relevance_score=relevance_score,
                static_score=round(static_score, 4),
                jacoco_score=jacoco_score,
                graph_distance=dist,
                coverage_available=coverage_available,
                duration_seconds=test.duration_seconds,
                matched_changed_methods=tuple(sorted(set(matched_methods))),
                matched_changed_classes=tuple(sorted(matched_classes)),
                evidence_reasons=tuple(reasons),
            )
        )

    scores.sort(key=lambda item: (-item.relevance_score, item.test_name))
    return scores


def _parse_tree_java_files(commit_tree) -> dict[str, JavaFileInfo]:
    """Parse all .java blobs from a GitPython Commit tree without mutating working dir."""
    files: dict[str, JavaFileInfo] = {}
    for blob in commit_tree.traverse():
        if blob.type == "blob" and blob.path.endswith(".java"):
            raw = blob.data_stream.read()
            files[blob.path.replace("\\", "/")] = parse_java_source(raw, file_path=blob.path)
    return files


def analyze_change_and_map_tests(
    repo_path: str | Path,
    base_ref: str | None = None,
    head_ref: str = "HEAD",
    commit_sha: str | None = None,
    surefire_dir: str | Path | None = None,
    jacoco_xml_path: str | Path | None = None,
    per_test_coverage: dict[str, set[str]] | None = None,
) -> dict[str, object]:
    """Run end-to-end repository analysis on a Java Git repo at any commit or ref range."""
    root = Path(repo_path)
    if not root.exists():
        raise FileNotFoundError(f"Repository path does not exist: {root}")

    repo = Repo(root, search_parent_directories=True)
    if commit_sha is not None:
        changed_files = extract_commit_diff(root, commit_sha)
        head_commit = repo.commit(commit_sha)
        base_commit = head_commit.parents[0] if head_commit.parents else None
    elif base_ref is not None:
        changed_files = extract_ref_diff(root, base_ref, head_ref)
        head_commit = repo.commit(head_ref)
        base_commit = repo.commit(base_ref)
    else:
        raise ValueError("Specify either commit_sha or base_ref to extract a diff.")

    head_map = _parse_tree_java_files(head_commit.tree)

    base_map: dict[str, JavaFileInfo] = {}
    if base_commit is not None:
        for cf in changed_files:
            if not cf.is_java:
                continue
            target_path = cf.old_path or cf.path
            try:
                blob = base_commit.tree / target_path
                base_map[target_path] = parse_java_source(
                    blob.data_stream.read(), file_path=target_path
                )
            except KeyError:
                continue

    parsed_files = [head_map[k] for k in sorted(head_map)]
    changed_methods = map_diff_to_methods(changed_files, head_map, base_files=base_map)
    dep_graph = build_dependency_graph(parsed_files)

    surefire_stats = parse_surefire_dir(surefire_dir) if surefire_dir else None
    jacoco_data = parse_jacoco_xml(jacoco_xml_path) if jacoco_xml_path else None

    tests = discover_tests(parsed_files, surefire_stats=surefire_stats)
    ranked_tests = map_tests_to_change(
        tests=tests,
        changed_files=changed_files,
        changed_methods=changed_methods,
        dependency_graph=dep_graph,
        per_test_coverage=per_test_coverage,
        aggregate_jacoco=jacoco_data,
    )

    return {
        "changed_files": changed_files,
        "changed_methods": changed_methods,
        "dependency_graph": dep_graph,
        "discovered_tests": tests,
        "ranked_tests": ranked_tests,
    }
