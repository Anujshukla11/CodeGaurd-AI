"""Unit and integration tests for dependency_graph and test_mapper."""

from __future__ import annotations

from pathlib import Path

from git import Actor, Repo
import pytest

from repository_analyzer.ast_parser import parse_java_source
from repository_analyzer.dependency_graph import (
    build_dependency_graph,
    compute_impact_distances,
    graph_stats,
)
from repository_analyzer.test_mapper import (
    analyze_change_and_map_tests,
    discover_tests,
    parse_jacoco_xml,
    parse_surefire_xml,
)


def test_dependency_graph_edges_impact_distance_and_generic_filtering() -> None:
    files = [
        parse_java_source(
            "package app.core;\npublic class Engine {\n  public int compute() { return 1; }\n  public String toString() { return \"e\"; }\n}\n",
            "src/main/java/app/core/Engine.java",
        ),
        parse_java_source(
            "package app.svc;\nimport app.core.Engine;\npublic class Runner {\n  public int run() { return new Engine().compute(); }\n}\n",
            "src/main/java/app/svc/Runner.java",
        ),
        parse_java_source(
            "package app.unrelated;\npublic class Other { public String toString() { return \"o\"; } }\n",
            "src/main/java/app/unrelated/Other.java",
        ),
        parse_java_source(
            "package app.test;\nimport app.svc.Runner;\nimport org.junit.jupiter.api.Test;\npublic class RunnerTest {\n  @Test void testRun() { new Runner().run(); }\n}\n",
            "src/test/java/app/test/RunnerTest.java",
        ),
    ]

    graph = build_dependency_graph(files)
    stats = graph_stats(graph)
    assert stats["num_nodes"] == 4
    assert stats["num_test_classes"] == 1
    assert graph.has_edge("app.svc.Runner", "app.core.Engine")
    assert graph.has_edge("app.test.RunnerTest", "app.svc.Runner")
    # Unrelated class sharing only toString() must not be falsely linked
    assert not graph.has_edge("app.unrelated.Other", "app.core.Engine")

    distances = compute_impact_distances(graph, {"app.core.Engine"}, max_hops=3)
    assert distances["app.core.Engine"] == 0
    assert distances["app.svc.Runner"] == 1
    assert distances["app.test.RunnerTest"] == 2
    assert "app.unrelated.Other" not in distances


def test_parse_surefire_and_jacoco_xml(tmp_path: Path) -> None:
    surefire = tmp_path / "TEST-CalculatorTest.xml"
    surefire.write_text(
        """<testsuite name="com.example.CalculatorTest" tests="2" failures="1" time="0.25">
  <testcase classname="com.example.CalculatorTest" name="testAdd" time="0.012"/>
  <testcase classname="com.example.CalculatorTest" name="testDivide(int)[1]" time="0.045">
    <failure message="expected 2"/>
  </testcase>
</testsuite>""",
        encoding="utf-8",
    )
    sf = parse_surefire_xml(surefire)
    assert sf[("com.example.CalculatorTest", "testAdd")] == {
        "duration_seconds": 0.012,
        "status": "passed",
    }
    assert sf[("com.example.CalculatorTest", "testDivide")] == {
        "duration_seconds": 0.045,
        "status": "failed",
    }

    jacoco = tmp_path / "jacoco.xml"
    jacoco.write_text(
        """<report name="demo">
  <package name="com/example">
    <class name="com/example/Calculator" sourcefilename="Calculator.java">
      <method name="divide" desc="(II)I">
        <counter type="LINE" missed="0" covered="3"/>
      </method>
    </class>
    <sourcefile name="Calculator.java">
      <line nr="12" mi="0" ci="2"/>
    </sourcefile>
  </package>
</report>""",
        encoding="utf-8",
    )
    cov = parse_jacoco_xml(jacoco)
    assert "com.example.Calculator" in cov["covered_classes"]
    assert "com.example.Calculator.divide" in cov["covered_methods"]
    assert 12 in cov["covered_lines"]["com/example/Calculator.java"]

    with pytest.raises(FileNotFoundError):
        parse_jacoco_xml(tmp_path / "missing.xml")


def test_end_to_end_analyze_change_and_map_tests_on_git_repo(tmp_path: Path) -> None:
    repo = Repo.init(tmp_path)
    author = Actor("Dev", "dev@example.com")

    calc_path = tmp_path / "src/main/java/com/demo/Calculator.java"
    str_path = tmp_path / "src/main/java/com/demo/StringUtil.java"
    calc_test_path = tmp_path / "src/test/java/com/demo/CalculatorTest.java"
    str_test_path = tmp_path / "src/test/java/com/demo/StringUtilTest.java"
    reports_dir = tmp_path / "target/surefire-reports"

    for p in (calc_path, str_path, calc_test_path, str_test_path):
        p.parent.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    calc_path.write_text(
        "package com.demo;\npublic class Calculator {\n  public int divide(int a, int b) { return a / b; }\n}\n",
        encoding="utf-8",
    )
    str_path.write_text(
        "package com.demo;\npublic class StringUtil {\n  public String trim(String s) { return s.trim(); }\n}\n",
        encoding="utf-8",
    )
    calc_test_path.write_text(
        "package com.demo;\nimport org.junit.jupiter.api.Test;\npublic class CalculatorTest {\n  @Test public void testDivide() { new Calculator().divide(4, 2); }\n}\n",
        encoding="utf-8",
    )
    str_test_path.write_text(
        "package com.demo;\nimport org.junit.jupiter.api.Test;\npublic class StringUtilTest {\n  @Test public void testTrim() { new StringUtil().trim(\"a\"); }\n}\n",
        encoding="utf-8",
    )
    repo.index.add(
        [
            "src/main/java/com/demo/Calculator.java",
            "src/main/java/com/demo/StringUtil.java",
            "src/test/java/com/demo/CalculatorTest.java",
            "src/test/java/com/demo/StringUtilTest.java",
        ]
    )
    repo.index.commit("base commit", author=author, committer=author)

    # Modify only Calculator.divide
    calc_path.write_text(
        "package com.demo;\npublic class Calculator {\n  public int divide(int a, int b) {\n    if (b == 0) return 0;\n    return a / b;\n  }\n}\n",
        encoding="utf-8",
    )
    repo.index.add(["src/main/java/com/demo/Calculator.java"])
    fix_commit = repo.index.commit("guard zero division", author=author, committer=author)

    (reports_dir / "TEST-com.demo.CalculatorTest.xml").write_text(
        '<testsuite name="com.demo.CalculatorTest"><testcase classname="com.demo.CalculatorTest" name="testDivide" time="0.020"/></testsuite>',
        encoding="utf-8",
    )

    result = analyze_change_and_map_tests(
        repo_path=tmp_path,
        commit_sha=fix_commit.hexsha,
        surefire_dir=reports_dir,
        per_test_coverage={"com.demo.CalculatorTest.testDivide": {"com.demo.Calculator.divide"}},
    )

    changed_methods = result["changed_methods"]
    assert len(changed_methods) == 1
    assert changed_methods[0].qualified_name == "com.demo.Calculator.divide"

    ranked = result["ranked_tests"]
    assert len(ranked) == 2
    assert ranked[0].test_name == "com.demo.CalculatorTest.testDivide"
    assert ranked[0].relevance_score > ranked[1].relevance_score
    assert ranked[0].coverage_available is True
    assert ranked[0].duration_seconds == 0.020
    assert "com.demo.Calculator.divide" in ranked[0].matched_changed_methods
    assert ranked[1].test_name == "com.demo.StringUtilTest.testTrim"
    assert ranked[1].static_score == 0.0


def test_typed_contract_edges_override_provenance_and_no_wildcard_clique() -> None:
    files = [
        parse_java_source(
            "package com.auth;\npublic interface AuthProvider {\n  boolean authenticate(String user);\n}\n",
            "src/main/java/com/auth/AuthProvider.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class AuthException extends RuntimeException {}\n",
            "src/main/java/com/auth/AuthException.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class JwtAuthProvider implements AuthProvider {\n  @Override public boolean authenticate(String user) { return true; }\n  private void helper() {}\n}\n",
            "src/main/java/com/auth/JwtAuthProvider.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class SessionManager {\n  private AuthProvider provider;\n  public boolean validate(AuthProvider p) throws AuthException { helper(); return true; }\n  private void helper() {}\n}\n",
            "src/main/java/com/auth/SessionManager.java",
        ),
        parse_java_source(
            "package com.api;\nimport com.auth.*;\npublic class HealthController {\n  public String ping() { return \"ok\"; }\n}\n",
            "src/main/java/com/api/HealthController.java",
        ),
    ]

    # Default graph: NO wildcard clique edges (`imports_pkg`), rich contract edges with provenance
    g = build_dependency_graph(files)
    assert not g.has_edge("com.api.HealthController", "com.auth.AuthProvider")
    assert "overrides" in g["com.auth.JwtAuthProvider"]["com.auth.AuthProvider"]["edge_types"]
    assert g["com.auth.JwtAuthProvider"]["com.auth.AuthProvider"]["provenance"] == "syntax_direct"

    sm_to_ap = g["com.auth.SessionManager"]["com.auth.AuthProvider"]
    assert "field_type" in sm_to_ap["edge_types"]
    assert "param_type" in sm_to_ap["edge_types"]
    assert sm_to_ap["provenance"] == "syntax_direct"

    assert "throws_type" in g["com.auth.SessionManager"]["com.auth.AuthException"]["edge_types"]
    # SessionManager calling its own helper() must NOT falsely link to JwtAuthProvider.helper()
    assert not g.has_edge("com.auth.SessionManager", "com.auth.JwtAuthProvider")

    # Wildcard opt-in graph records `package_wildcard`, yet default impact BFS ignores it
    gw = build_dependency_graph(files, include_wildcard_imports=True)
    assert gw["com.api.HealthController"]["com.auth.AuthProvider"]["provenance"] == "package_wildcard"
    d_default = compute_impact_distances(gw, {"com.auth.AuthProvider"}, max_hops=3)
    assert "com.auth.SessionManager" in d_default
    assert "com.auth.JwtAuthProvider" in d_default
    assert "com.api.HealthController" not in d_default
    d_wild = compute_impact_distances(gw, {"com.auth.AuthProvider"}, max_hops=3, include_wildcard_edges=True)
    assert "com.api.HealthController" in d_wild


def test_field_receiver_mapping_resolves_this_field_and_prevents_false_collision() -> None:
    files = [
        parse_java_source(
            "package com.auth;\npublic class AuthService {\n  public boolean verify(String t) { return true; }\n}\n",
            "src/main/java/com/auth/AuthService.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class UnrelatedVerifier {\n  public boolean verify(String t) { return false; }\n}\n",
            "src/main/java/com/auth/UnrelatedVerifier.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class AuthController {\n"
            "  private final AuthService authService;\n"
            "  public AuthController(AuthService authService) { this.authService = authService; }\n"
            "  public boolean check(String t) { return this.authService.verify(t); }\n"
            "}\n",
            "src/main/java/com/auth/AuthController.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class BaseHandler {\n  protected void validate(String t) {}\n}\n",
            "src/main/java/com/auth/BaseHandler.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class UnrelatedValidator {\n  public void validate(String t) {}\n}\n",
            "src/main/java/com/auth/UnrelatedValidator.java",
        ),
        parse_java_source(
            "package com.auth;\npublic class SubHandler extends BaseHandler {\n"
            "  private AuthService svc;\n"
            "  public boolean handle(String t) { super.validate(t); return svc.verify(t); }\n"
            "}\n",
            "src/main/java/com/auth/SubHandler.java",
        ),
    ]

    ctrl = files[2].classes[0]
    assert dict(ctrl.field_type_map) == {"authService": "AuthService"}
    assert "this.authService.verify" in {m.name: m for m in ctrl.methods}["check"].calls

    g = build_dependency_graph(files)
    edge = g["com.auth.AuthController"]["com.auth.AuthService"]
    assert "calls" in edge["edge_types"]
    assert edge["provenance"] == "syntax_direct"
    # Duplicate bare `verify` must NOT heuristically attach to UnrelatedVerifier
    assert not g.has_edge("com.auth.AuthController", "com.auth.UnrelatedVerifier")

    # Bare field receiver `svc.verify(t)` and `super.validate(t)` resolve cleanly with zero false collision
    assert "calls" in g["com.auth.SubHandler"]["com.auth.AuthService"]["edge_types"]
    assert g["com.auth.SubHandler"]["com.auth.AuthService"]["provenance"] == "syntax_direct"
    assert not g.has_edge("com.auth.SubHandler", "com.auth.UnrelatedVerifier")
    assert "calls" in g["com.auth.SubHandler"]["com.auth.BaseHandler"]["edge_types"]
    assert not g.has_edge("com.auth.SubHandler", "com.auth.UnrelatedValidator")


def test_instantiates_distinguished_from_signature_and_generic_types() -> None:
    files = [
        parse_java_source("package com.shop;\npublic class Owner {}\n", "src/main/java/com/shop/Owner.java"),
        parse_java_source("package com.shop;\npublic class Pet {}\n", "src/main/java/com/shop/Pet.java"),
        parse_java_source(
            "package com.shop;\nimport java.util.List;\nimport java.util.Map;\n"
            "public interface OwnerRepo {\n"
            "  List<Owner> findAll(Map<String, List<Owner>> filter);\n"
            "}\n",
            "src/main/java/com/shop/OwnerRepo.java",
        ),
        parse_java_source(
            "package com.shop;\nimport java.util.ArrayList;\nimport java.util.List;\n"
            "public class OwnerFactory {\n"
            "  public Owner create(Owner template) {\n"
            "    List<Pet> pets = new ArrayList<Pet>();\n"
            "    return new Owner();\n"
            "  }\n"
            "}\n",
            "src/main/java/com/shop/OwnerFactory.java",
        ),
        parse_java_source(
            "package com.shop;\npublic class OwnerViewer {\n"
            "  public Owner echo(Owner o) { return o; }\n"
            "}\n",
            "src/main/java/com/shop/OwnerViewer.java",
        ),
    ]

    # Backward compatibility: referenced_types still contains signature types
    repo_m = files[2].classes[0].methods[0]
    assert "Owner" in repo_m.referenced_types
    assert repo_m.instantiated_types == ()
    assert "Owner" in repo_m.generic_arg_types

    g = build_dependency_graph(files)

    repo_edge = g["com.shop.OwnerRepo"]["com.shop.Owner"]
    assert "instantiates" not in repo_edge["edge_types"]
    assert "generic_type" in repo_edge["edge_types"]
    assert "param_type" in repo_edge["edge_types"]
    assert "return_type" in repo_edge["edge_types"]

    viewer_edge = g["com.shop.OwnerViewer"]["com.shop.Owner"]
    assert "instantiates" not in viewer_edge["edge_types"]
    assert "param_type" in viewer_edge["edge_types"]
    assert "return_type" in viewer_edge["edge_types"]

    factory_owner = g["com.shop.OwnerFactory"]["com.shop.Owner"]
    assert "instantiates" in factory_owner["edge_types"]
    assert "param_type" in factory_owner["edge_types"]
    assert "return_type" in factory_owner["edge_types"]

    # `new ArrayList<Pet>()` instantiates ArrayList, NOT Pet (Pet is a generic argument)
    factory_pet = g["com.shop.OwnerFactory"]["com.shop.Pet"]
    assert "instantiates" not in factory_pet["edge_types"]
    assert "generic_type" in factory_pet["edge_types"]


def test_spring_test_annotation_class_literals_isolated_and_filtered() -> None:
    files = [
        parse_java_source("package com.web;\npublic class OwnerController {}\n", "src/main/java/com/web/OwnerController.java"),
        parse_java_source("package com.web;\npublic class PetController {}\n", "src/main/java/com/web/PetController.java"),
        parse_java_source("package com.web;\npublic class PetTypeFormatter {}\n", "src/main/java/com/web/PetTypeFormatter.java"),
        parse_java_source("package com.web;\npublic class SecretFilter {}\n", "src/main/java/com/web/SecretFilter.java"),
        parse_java_source("package com.web;\npublic class UnrelatedTarget {}\n", "src/main/java/com/web/UnrelatedTarget.java"),
        parse_java_source(
            "package com.web;\n"
            "import org.junit.jupiter.api.Test;\n"
            "import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;\n"
            "@WebMvcTest(OwnerController.class)\n"
            "class DirectSliceTests { @Test void ok() {} }\n",
            "src/test/java/com/web/DirectSliceTests.java",
        ),
        parse_java_source(
            "package com.web;\n"
            "import org.junit.jupiter.api.Test;\n"
            "import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;\n"
            "import org.springframework.context.annotation.ComponentScan;\n"
            "import org.springframework.context.annotation.FilterType;\n"
            "@WebMvcTest(value = PetController.class,\n"
            "  includeFilters = @ComponentScan.Filter(value = PetTypeFormatter.class, type = FilterType.ASSIGNABLE_TYPE),\n"
            "  excludeFilters = @ComponentScan.Filter(value = SecretFilter.class, type = FilterType.ASSIGNABLE_TYPE))\n"
            "class FilteredSliceTests { @Test void ok() {} }\n",
            "src/test/java/com/web/FilteredSliceTests.java",
        ),
        parse_java_source(
            "package com.web;\n"
            "import org.junit.jupiter.api.Test;\n"
            "import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;\n"
            "@WebMvcTest({OwnerController.class, PetController.class})\n"
            "class MultiSliceTests { @Test void ok() {} }\n",
            "src/test/java/com/web/MultiSliceTests.java",
        ),
        parse_java_source(
            "package com.web;\n"
            "import org.junit.jupiter.api.Test;\n"
            "import com.custom.CustomNote;\n"
            "import com.custom.Import;\n"
            "@CustomNote(UnrelatedTarget.class)\n"
            "@Import(UnrelatedTarget.class)\n"
            "class NonSpringAnnotationTests { @Test void ok() {} }\n",
            "src/test/java/com/web/NonSpringAnnotationTests.java",
        ),
    ]

    g = build_dependency_graph(files)

    # Positional `@WebMvcTest(OwnerController.class)`
    e_direct = g["com.web.DirectSliceTests"]["com.web.OwnerController"]
    assert "test_annotation" in e_direct["edge_types"]
    assert e_direct["provenance"] == "syntax_direct"

    # Named `value = ...` + nested `includeFilters` included; `excludeFilters` excluded!
    assert "test_annotation" in g["com.web.FilteredSliceTests"]["com.web.PetController"]["edge_types"]
    assert "test_annotation" in g["com.web.FilteredSliceTests"]["com.web.PetTypeFormatter"]["edge_types"]
    assert not g.has_edge("com.web.FilteredSliceTests", "com.web.SecretFilter")

    # Array `{OwnerController.class, PetController.class}`
    assert "test_annotation" in g["com.web.MultiSliceTests"]["com.web.OwnerController"]["edge_types"]
    assert "test_annotation" in g["com.web.MultiSliceTests"]["com.web.PetController"]["edge_types"]

    # Unrelated custom annotations & non-Spring `com.custom.Import` must NOT emit edges
    assert not g.has_edge("com.web.NonSpringAnnotationTests", "com.web.UnrelatedTarget")


def test_interface_extends_inheritance_generics_and_impact_propagation() -> None:
    from repository_analyzer.dependency_graph import compute_impact_distances

    files = [
        parse_java_source("package com.repo;\npublic class Owner {}\n", "src/main/java/com/repo/Owner.java"),
        parse_java_source("package com.repo;\npublic class User {}\n", "src/main/java/com/repo/User.java"),
        parse_java_source(
            "package com.repo;\npublic interface ReadService { User get(); }\n",
            "src/main/java/com/repo/ReadService.java",
        ),
        parse_java_source(
            "package com.repo;\npublic interface WriteService<T> { void save(T item); }\n",
            "src/main/java/com/repo/WriteService.java",
        ),
        parse_java_source(
            "package com.repo;\n"
            "public interface AdminService extends ReadService, WriteService<User> {}\n",
            "src/main/java/com/repo/AdminService.java",
        ),
        parse_java_source(
            "package com.repo;\n"
            "import org.springframework.data.jpa.repository.JpaRepository;\n"
            "public interface OwnerRepository extends JpaRepository<Owner, Integer> {}\n",
            "src/main/java/com/repo/OwnerRepository.java",
        ),
    ]

    owner_repo_cls = files[5].classes[0]
    assert owner_repo_cls.superclass is None
    assert owner_repo_cls.interfaces == ()
    assert owner_repo_cls.extended_interfaces == ("JpaRepository",)
    assert "Owner" in owner_repo_cls.generic_arg_types

    admin_cls = files[4].classes[0]
    assert admin_cls.interfaces == ()
    assert admin_cls.extended_interfaces == ("ReadService", "WriteService")
    assert "User" in admin_cls.generic_arg_types

    g = build_dependency_graph(files)

    # External `JpaRepository` skipped (no dangling node), generic arg `Owner` linked accurately
    assert not g.has_node("JpaRepository")
    assert g["com.repo.OwnerRepository"]["com.repo.Owner"]["edge_types"] == ("generic_type",)
    assert g["com.repo.OwnerRepository"]["com.repo.Owner"]["provenance"] == "syntax_direct"

    # Internal multiple interface inheritance emits `extends` (never `implements` or `instantiates`)
    e_read = g["com.repo.AdminService"]["com.repo.ReadService"]
    assert "extends" in e_read["edge_types"]
    assert "implements" not in e_read["edge_types"]
    assert e_read["provenance"] == "syntax_direct"

    e_write = g["com.repo.AdminService"]["com.repo.WriteService"]
    assert "extends" in e_write["edge_types"]
    assert "implements" not in e_write["edge_types"]
    assert e_write["provenance"] == "syntax_direct"

    e_user = g["com.repo.AdminService"]["com.repo.User"]
    assert e_user["edge_types"] == ("generic_type",)
    assert "instantiates" not in e_user["edge_types"]

    # Reverse impact propagation from ReadService reaches AdminService at 1 hop
    dists = compute_impact_distances(g, {"com.repo.ReadService"}, max_hops=2)
    assert dists["com.repo.AdminService"] == 1


def test_nested_classes_do_not_inherit_unused_outer_file_imports() -> None:
    files = [
        parse_java_source("package com.svc;\npublic class UserService { public void load() {} }\n", "src/main/java/com/svc/UserService.java"),
        parse_java_source("package com.audit;\npublic class AuditLog { public void record() {} }\n", "src/main/java/com/audit/AuditLog.java"),
        parse_java_source("package com.shared;\npublic class SharedConfig {}\n", "src/main/java/com/shared/SharedConfig.java"),
        parse_java_source(
            "package com.web;\n"
            "import com.svc.UserService;\n"
            "import com.audit.AuditLog;\n"
            "import com.shared.SharedConfig;\n"
            "public class AccountResource {\n"
            "  private final UserService userService;\n"
            "  private final SharedConfig config;\n"
            "  public AccountResource(UserService userService, SharedConfig config) {\n"
            "    this.userService = userService;\n"
            "    this.config = config;\n"
            "  }\n"
            "  public void run() { userService.load(); }\n"
            "  public static class AccountResourceException extends RuntimeException {\n"
            "    public AccountResourceException(String message) { super(message); }\n"
            "  }\n"
            "  public static class AuditHook {\n"
            "    private final AuditLog auditLog;\n"
            "    private final SharedConfig sharedConfig;\n"
            "    public AuditHook(AuditLog auditLog, SharedConfig sharedConfig) {\n"
            "      this.auditLog = auditLog;\n"
            "      this.sharedConfig = sharedConfig;\n"
            "    }\n"
            "    public void emit() { auditLog.record(); }\n"
            "  }\n"
            "}\n",
            "src/main/java/com/web/AccountResource.java",
        ),
    ]

    g = build_dependency_graph(files)
    # Outer class retains its legitimate dependencies
    assert "imports" in g["com.web.AccountResource"]["com.svc.UserService"]["edge_types"]
    assert "imports" in g["com.web.AccountResource"]["com.shared.SharedConfig"]["edge_types"]
    # Unrelated nested exception class must NOT inherit UserService / AuditLog / SharedConfig imports
    assert not g.has_edge("com.web.AccountResource.AccountResourceException", "com.svc.UserService")
    assert not g.has_edge("com.web.AccountResource.AccountResourceException", "com.audit.AuditLog")
    assert not g.has_edge("com.web.AccountResource.AccountResourceException", "com.shared.SharedConfig")
    # Nested class with genuine references retains AuditLog and SharedConfig, NOT UserService
    assert "imports" in g["com.web.AccountResource.AuditHook"]["com.audit.AuditLog"]["edge_types"]
    assert "field_type" in g["com.web.AccountResource.AuditHook"]["com.audit.AuditLog"]["edge_types"]
    assert "imports" in g["com.web.AccountResource.AuditHook"]["com.shared.SharedConfig"]["edge_types"]
    assert not g.has_edge("com.web.AccountResource.AuditHook", "com.svc.UserService")





