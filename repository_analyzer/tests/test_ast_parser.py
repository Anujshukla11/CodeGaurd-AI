"""Unit tests for repository_analyzer.ast_parser."""

from __future__ import annotations

from repository_analyzer.ast_parser import map_diff_to_methods, parse_java_source
from repository_analyzer.git_diff import parse_unified_diff

_SAMPLE_CALC = """
package com.example.calc;

import java.util.List;
import static java.lang.Math.max;

public class Calculator extends BaseCalc implements Auditable {
    public Calculator() {}

    public int add(int a, int b) {
        if (a > 0 && b > 0) {
            return helper(a + b);
        }
        return new Helper().compute(b);
    }

    private int helper(int v) {
        return max(v, 0);
    }

    static class InnerStats {
        public void record() {}
    }
}
"""

_SAMPLE_TEST = """
package com.example.calc;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;

public class CalculatorTest {
    @Test
    public void testAddPositive() {
        Calculator c = new Calculator();
        c.add(1, 2);
    }

    @ParameterizedTest
    public void testAddParam(int x) {
        Calculator c = new Calculator();
        c.add(x, 1);
    }
}
"""


def test_parse_java_source_extracts_classes_methods_complexity_and_calls() -> None:
    info = parse_java_source(_SAMPLE_CALC, file_path="src/main/java/com/example/calc/Calculator.java")
    assert info.package == "com.example.calc"
    assert "java.util.List" in info.imports
    assert not info.has_parse_errors

    by_name = {c.name: c for c in info.classes}
    assert "Calculator" in by_name
    assert "Calculator.InnerStats" in by_name

    calc = by_name["Calculator"]
    assert calc.qualified_name == "com.example.calc.Calculator"
    assert calc.superclass == "BaseCalc"
    assert calc.interfaces == ("Auditable",)
    assert not calc.is_test_class

    methods = {m.name: m for m in calc.methods}
    assert methods["Calculator"].is_constructor
    assert methods["add"].parameters_count == 2
    # Base 1 + if_statement (+1) + && (+1) = 3
    assert methods["add"].cyclomatic_complexity == 3
    assert "helper" in methods["add"].calls
    assert "compute" in methods["add"].calls
    assert "Helper" in methods["add"].referenced_types


def test_parse_java_source_identifies_junit_tests() -> None:
    info = parse_java_source(_SAMPLE_TEST, file_path="src/test/java/com/example/calc/CalculatorTest.java")
    assert len(info.classes) == 1
    cls = info.classes[0]
    assert cls.is_test_class
    assert all(m.is_test for m in cls.methods)
    assert "Test" in cls.methods[0].annotations
    assert "ParameterizedTest" in cls.methods[1].annotations


def test_parse_java_source_identifies_junit3_testcase_methods() -> None:
    junit3_src = """package org.apache.commons.lang3;
import junit.framework.TestCase;
public class StringUtilsTest extends TestCase {
    public void helper() {}
    public void testTrim() { helper(); }
}
"""
    info = parse_java_source(junit3_src, file_path="src/test/java/org/apache/commons/lang3/StringUtilsTest.java")
    cls = info.classes[0]
    assert cls.is_test_class
    methods = {m.name: m for m in cls.methods}
    assert methods["testTrim"].is_test
    assert not methods["helper"].is_test


def test_map_diff_to_methods_tracks_modified_added_and_deleted_methods() -> None:
    base_src = """package p;
public class Svc {
    public int keep() { return 1; }
    public int toModify(int x) { return x + 1; }
    public int toDelete() { return 99; }
}
"""
    head_src = """package p;
public class Svc {
    public int keep() { return 1; }
    public int toModify(int x) {
        if (x < 0) return 0;
        return x + 1;
    }
}
"""
    diff_text = "\n".join(
        [
            "diff --git a/src/Svc.java b/src/Svc.java",
            "--- a/src/Svc.java",
            "+++ b/src/Svc.java",
            "@@ -4 +4,4 @@",
            "-    public int toModify(int x) { return x + 1; }",
            "+    public int toModify(int x) {",
            "+        if (x < 0) return 0;",
            "+        return x + 1;",
            "+    }",
            "@@ -5 +8,0 @@",
            "-    public int toDelete() { return 99; }",
            "diff --git a/src/BrandNew.java b/src/BrandNew.java",
            "new file mode 100644",
            "--- /dev/null",
            "+++ b/src/BrandNew.java",
            "@@ -0,0 +1,3 @@",
            "+package p;",
            "+public class BrandNew { void run() {} }",
        ]
    )
    changed_files = parse_unified_diff(diff_text)
    head_map = {
        "src/Svc.java": parse_java_source(head_src, "src/Svc.java"),
        "src/BrandNew.java": parse_java_source("package p;\npublic class BrandNew { void run() {} }\n", "src/BrandNew.java"),
    }
    base_map = {"src/Svc.java": parse_java_source(base_src, "src/Svc.java")}

    changed_methods = map_diff_to_methods(changed_files, head_map, base_files=base_map)
    reasons = {cm.qualified_name: cm.change_reason for cm in changed_methods}

    assert reasons["p.Svc.toModify"] == "modified"
    assert reasons["p.Svc.toDelete"] == "deleted"
    assert reasons["p.BrandNew.run"] == "added"
    assert "p.Svc.keep" not in reasons


def test_parse_fields_signatures_overloads_throws_and_override() -> None:
    src = """package com.auth;

public class AuthController {
    private AuthService authService;
    private List<SessionToken> tokens;

    @Override
    public SessionToken verify(User u) throws AuthException {
        return authService.check(u);
    }

    public SessionToken verify(String rawToken) {
        return null;
    }
}
"""
    info = parse_java_source(src, "src/main/java/com/auth/AuthController.java")
    cls = info.classes[0]
    assert "AuthService" in cls.field_types
    assert "List" in cls.field_types
    assert "SessionToken" in cls.field_types

    sigs = {m.signature_key: m for m in cls.methods}
    assert "com.auth.AuthController.verify(User)" in sigs
    assert "com.auth.AuthController.verify(String)" in sigs
    assert sigs["com.auth.AuthController.verify(User)"].return_type == "SessionToken"
    assert sigs["com.auth.AuthController.verify(User)"].thrown_types == ("AuthException",)
    assert sigs["com.auth.AuthController.verify(User)"].is_override is True
    assert sigs["com.auth.AuthController.verify(String)"].is_override is False

    # Verify map_diff_to_methods preserves both modified overloads independently
    diff_text = "\n".join(
        [
            "diff --git a/src/main/java/com/auth/AuthController.java b/src/main/java/com/auth/AuthController.java",
            "--- a/src/main/java/com/auth/AuthController.java",
            "+++ b/src/main/java/com/auth/AuthController.java",
            "@@ -8 +8 @@",
            "-        return authService.check(u);",
            "+        return authService.check(u);",
            "@@ -12 +12 @@",
            "-        return null;",
            "+        return null;",
        ]
    )
    changed_methods = map_diff_to_methods(
        parse_unified_diff(diff_text),
        {"src/main/java/com/auth/AuthController.java": info},
    )
    changed_keys = {cm.signature_key for cm in changed_methods}
    assert changed_keys == {
        "com.auth.AuthController.verify(User)",
        "com.auth.AuthController.verify(String)",
    }


def test_source_root_classification_for_prod_test_helpers_and_nested_classes() -> None:
    from architecture_intelligence import build_architecture_graph, compute_component_metrics, summarize_architecture_metrics

    files = [
        # 1. Helper under src/test/java without @Test or Test/IT suffix -> MUST be test!
        parse_java_source(
            "package com.app.domain;\n"
            "public class BankAccountTestSamples { public static Object build() { return null; } }\n",
            "src/test/java/com/app/domain/BankAccountTestSamples.java",
        ),
        # 2. Unconventionally named test helper under src/test/java -> MUST be test!
        parse_java_source(
            "package com.app.domain;\n"
            "public class DomainAsserts { public static void check() {} }\n",
            "src/test/java/com/app/domain/DomainAsserts.java",
        ),
        # 3. Production class under src/main/java whose name contains/ends with `Test` -> MUST be prod!
        parse_java_source(
            "package com.app.ab;\n"
            "public class AbTest {\n"
            "  public void runExperiment() {}\n"
            "  public static class TestBucket {}\n"
            "}\n",
            "src/main/java/com/app/ab/AbTest.java",
        ),
        # 4. Production class under src/main/java with nested class -> both prod!
        parse_java_source(
            "package com.app.web;\n"
            "public class OwnerResource {\n"
            "  public static class OwnerException extends RuntimeException {}\n"
            "}\n",
            "src/main/java/com/app/web/OwnerResource.java",
        ),
        # 5. Nested class inside test file without @Test -> MUST be test!
        parse_java_source(
            "package com.app.web;\n"
            "import org.junit.jupiter.api.Test;\n"
            "public class OwnerSpec {\n"
            "  @Test void works() {}\n"
            "  static class FixtureBuilder {}\n"
            "}\n",
            "src/test/java/com/app/web/OwnerSpec.java",
        ),
        # 6. Non-standard layout without src/main or src/test -> fallback uses @Test / suffix!
        parse_java_source(
            "package com.legacy;\npublic class BillingEngine {}\n",
            "legacy_src/com/legacy/BillingEngine.java",
        ),
        parse_java_source(
            "package com.legacy;\npublic class BillingEngineTest {}\n",
            "legacy_src/com/legacy/BillingEngineTest.java",
        ),
        parse_java_source(
            "package com.legacy;\nimport org.junit.jupiter.api.Test;\n"
            "public class BillingChecks { @Test void ok() {} }\n",
            "legacy_src/com/legacy/BillingChecks.java",
        ),
    ]

    by_q = {c.qualified_name: c.is_test_class for fi in files for c in fi.classes}
    assert by_q["com.app.domain.BankAccountTestSamples"] is True
    assert by_q["com.app.domain.DomainAsserts"] is True
    assert by_q["com.app.ab.AbTest"] is False
    assert by_q["com.app.ab.AbTest.TestBucket"] is False
    assert by_q["com.app.web.OwnerResource"] is False
    assert by_q["com.app.web.OwnerResource.OwnerException"] is False
    assert by_q["com.app.web.OwnerSpec"] is True
    assert by_q["com.app.web.OwnerSpec.FixtureBuilder"] is True
    assert by_q["com.legacy.BillingEngine"] is False
    assert by_q["com.legacy.BillingEngineTest"] is True
    assert by_q["com.legacy.BillingChecks"] is True

    # Verify downstream architecture summary counts reflect accurate prod/test split
    arch = build_architecture_graph(files)
    summary = summarize_architecture_metrics(arch, compute_component_metrics(arch))
    assert summary["num_prod_classes"] == 5
    assert summary["num_test_classes"] == 6

