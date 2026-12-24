"""Unit and end-to-end integration tests for `change_planner` (M1)."""

from __future__ import annotations

import json
from pathlib import Path
import time

from git import Repo
import pytest

from change_planner import (
    analyze_repository,
    match_planned_change,
    plan_change_impact,
    plan_to_dict,
    render_markdown_report,
)
from change_planner.__main__ import main as cli_main


def _write_java(root: Path, rel_path: str, content: str) -> Path:
    dest = root / rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    return dest


def _create_sample_git_repo(tmp_path: Path) -> Path:
    """Create a realistic miniature Java Git repo with direct, inferred, test & co-change links."""
    repo_dir = tmp_path / "auth_app"
    repo_dir.mkdir()

    _write_java(
        repo_dir,
        "src/main/java/com/app/auth/AuthService.java",
        """package com.app.auth;

public class AuthService {
    public boolean verifyToken(String token) {
        return token != null && token.startsWith("tok_");
    }
    public boolean verifyToken(String token, int maxAge) {
        return verifyToken(token) && maxAge > 0;
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/main/java/com/app/web/AuthController.java",
        """package com.app.web;

import com.app.auth.AuthService;

public class AuthController {
    private AuthService authService;

    public boolean login(String token) {
        return this.authService.verifyToken(token);
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/main/java/com/app/web/SessionGateway.java",
        """package com.app.web;

public class SessionGateway {
    private AuthController authController;

    public boolean openSession(String token) {
        return authController.login(token);
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/main/java/com/app/audit/AuditBanner.java",
        """package com.app.audit;

public class AuditBanner {
    public String banner() {
        return "v1";
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/main/java/com/app/billing/PaymentProcessor.java",
        """package com.app.billing;

public class PaymentProcessor {
    public boolean charge(int cents) { return cents > 0; }
}
""",
    )
    _write_java(
        repo_dir,
        "src/main/java/com/app/billing/PaymentValidator.java",
        """package com.app.billing;

public class PaymentValidator {
    public boolean isValid(int cents) { return cents > 0; }
}
""",
    )
    _write_java(
        repo_dir,
        "src/test/java/com/app/auth/AuthServiceTest.java",
        """package com.app.auth;

import org.junit.jupiter.api.Test;

public class AuthServiceTest {
    @Test
    public void testVerifyToken() {
        AuthService svc = new AuthService();
        svc.verifyToken("tok_1");
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/test/java/com/app/web/SessionGatewayTest.java",
        """package com.app.web;

import org.junit.jupiter.api.Test;

public class SessionGatewayTest {
    @Test
    public void testOpenSession() {
        SessionGateway gw = new SessionGateway();
        gw.openSession("tok_1");
    }
}
""",
    )
    _write_java(
        repo_dir,
        "src/test/java/com/app/billing/BillingTest.java",
        """package com.app.billing;

import org.junit.jupiter.api.Test;

public class BillingTest {
    @Test
    public void testCharge() {
        new PaymentProcessor().charge(100);
    }
}
""",
    )

    repo = Repo.init(repo_dir)
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "CodeGuard Test")
        cw.set_value("user", "email", "test@example.com")
    repo.index.add(["."])
    repo.index.commit("initial commit")

    # Create 2 co-change commits touching AuthService + AuditBanner (NO code dependency!)
    for idx in (2, 3):
        auth_p = repo_dir / "src/main/java/com/app/auth/AuthService.java"
        audit_p = repo_dir / "src/main/java/com/app/audit/AuditBanner.java"
        auth_p.write_text(auth_p.read_text(encoding="utf-8") + f"// rev {idx}\n", encoding="utf-8")
        audit_p.write_text(audit_p.read_text(encoding="utf-8").replace(f"v{idx-1}", f"v{idx}"), encoding="utf-8")
        repo.index.add(
            [
                "src/main/java/com/app/auth/AuthService.java",
                "src/main/java/com/app/audit/AuditBanner.java",
            ]
        )
        repo.index.commit(f"cochange rev {idx}")
        time.sleep(0.05)

    return repo_dir


def test_end_to_end_auth_service_separates_evidence_and_recommends_tests(tmp_path: Path) -> None:
    repo_dir = _create_sample_git_repo(tmp_path)
    analysis = analyze_repository(repo_dir)
    assert analysis.is_git_repo is True
    assert analysis.summary["num_prod_classes"] == 6
    assert analysis.summary["num_test_classes"] == 3
    assert analysis.summary["num_co_change_edges"] >= 1

    plan = plan_change_impact(analysis, "Modify the authentication logic in AuthService", max_hops=2)
    assert plan.analysis_status == "complete"
    assert plan.match_result.status == "matched"
    assert plan.match_result.is_ambiguous is False
    assert [t.qualified_name for t in plan.direct_targets] == ["com.app.auth.AuthService"]

    syntax_names = {i.qualified_name for i in plan.syntax_direct_impacts}
    cochange_names = {c.qualified_name for c in plan.historical_co_change}
    inferred_names = {i.qualified_name for i in plan.inferred_heuristic_impacts}

    assert "com.app.web.AuthController" in syntax_names
    assert "com.app.web.SessionGateway" in syntax_names
    # AuditBanner MUST appear ONLY in historical co-change, NEVER in structural impacts!
    assert "com.app.audit.AuditBanner" in cochange_names
    assert "com.app.audit.AuditBanner" not in syntax_names
    assert "com.app.audit.AuditBanner" not in inferred_names
    # Unrelated billing classes must not appear
    assert "com.app.billing.PaymentProcessor" not in syntax_names

    # Tests: AuthServiceTest mapped directly at max_hops=2; SessionGatewayTest is at hop 3
    rec_names = [r.test_name for r in plan.recommended_tests]
    assert rec_names == ["com.app.auth.AuthServiceTest"]
    assert plan.recommended_tests[0].provenance == "syntax_direct"
    assert "com.app.billing.BillingTest" not in rec_names
    assert plan.unreached_tests_count == 2
    assert any("does NOT guarantee" in lim for lim in plan.limitations)

    # Expanding max_hops=3 pulls in SessionGatewayTest (hop 3) while keeping BillingTest excluded
    plan_h3 = plan_change_impact(analysis, "Modify the authentication logic in AuthService", max_hops=3)
    rec_h3 = [r.test_name for r in plan_h3.recommended_tests]
    assert "com.app.auth.AuthServiceTest" in rec_h3
    assert "com.app.web.SessionGatewayTest" in rec_h3
    assert "com.app.billing.BillingTest" not in rec_h3
    assert plan_h3.unreached_tests_count == 1

    md = render_markdown_report(plan, analysis)
    assert "## 2. Direct Syntax Dependencies" in md
    assert "## 3. Inferred Heuristic Relationships" in md
    assert "## 4. Historical Git Co-Change Evidence" in md
    assert "## 6. Recommended Tests" in md
    assert "does NOT prove a direct code dependency" in md

    as_dict = plan_to_dict(plan, analysis)
    json.dumps(as_dict)  # Must be strictly JSON-serializable


def test_ambiguous_and_low_confidence_queries_never_fabricate_targets(tmp_path: Path) -> None:
    repo_dir = _create_sample_git_repo(tmp_path)
    analysis = analyze_repository(repo_dir)

    # 1. Generic stopword-only query -> no_query_tokens / low_confidence (never guesses!)
    r_stop = match_planned_change(analysis, "modify the app please")
    assert r_stop.status == "no_query_tokens"
    assert r_stop.is_ambiguous is True
    r_empty = match_planned_change(analysis, "Make the app better please")
    assert r_empty.status in ("no_query_tokens", "low_confidence")
    assert r_empty.is_ambiguous is True
    p_empty = plan_change_impact(analysis, "Make the app better please")
    assert p_empty.analysis_status == "needs_clarification"
    assert p_empty.recommended_tests == ()

    # 2. Tied candidates below default 0.60 -> low_confidence (never guesses),
    #    and tied candidates above min_confidence -> explicit "ambiguous" status
    r_tied_low = match_planned_change(analysis, "Update payment handling")
    assert r_tied_low.status == "low_confidence"
    assert r_tied_low.is_ambiguous is True
    assert {c.simple_name for c in r_tied_low.candidates[:2]} == {"PaymentProcessor", "PaymentValidator"}

    r_amb = match_planned_change(analysis, "Update payment handling", min_confidence=0.45)
    assert r_amb.status == "ambiguous"
    assert r_amb.is_ambiguous is True
    assert {c.simple_name for c in r_amb.candidates[:2]} == {"PaymentProcessor", "PaymentValidator"}

    # 3. Unknown component -> low_confidence
    r_miss = match_planned_change(analysis, "Refactor QuantumCryptoEngine")
    assert r_miss.status == "low_confidence"
    assert r_miss.is_ambiguous is True

    # 4. Explicit override resolves cleanly even for vague prompt
    p_override = plan_change_impact(
        analysis,
        "Make the app better please",
        target_classes=("com.app.auth.AuthService",),
    )
    assert p_override.analysis_status == "complete"
    assert p_override.target_source == "explicit_override"


def test_error_handling_non_git_parse_errors_and_no_tests(tmp_path: Path) -> None:
    # Missing path & file-not-dir
    with pytest.raises(FileNotFoundError):
        analyze_repository(tmp_path / "does_not_exist")
    single_file = tmp_path / "note.txt"
    single_file.write_text("hi", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        analyze_repository(single_file)

    # Non-Java folder
    empty_dir = tmp_path / "py_only"
    empty_dir.mkdir()
    (empty_dir / "main.py").write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(ValueError, match="No Java"):
        analyze_repository(empty_dir)

    # Non-Git Java repo with zero tests and one file containing syntax errors
    ng = tmp_path / "plain_java"
    _write_java(ng, "src/Foo.java", "public class Foo { public void run() {} }\n")
    _write_java(ng, "src/Broken.java", "public class Broken { void bad( { }\n")
    analysis = analyze_repository(ng)
    assert analysis.is_git_repo is False
    assert "src/Broken.java" in analysis.parse_error_files
    assert any("not a Git repository" in w for w in analysis.warnings)
    assert any("No JUnit test classes" in w for w in analysis.warnings)

    plan = plan_change_impact(analysis, "Change Foo")
    assert plan.analysis_status == "complete"
    assert plan.historical_co_change == ()
    assert plan.recommended_tests == ()
    assert any("No JUnit test classes" in n for n in plan.test_mapping_notes)


def test_cli_markdown_json_and_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repo_dir = _create_sample_git_repo(tmp_path)

    # Valid query -> exit 0, Markdown report
    rc_ok = cli_main([str(repo_dir), "--change", "Modify the authentication logic in AuthService"])
    out_md = capsys.readouterr().out
    assert rc_ok == 0
    assert "com.app.auth.AuthService" in out_md
    assert "com.app.audit.AuditBanner" in out_md

    # JSON output saved to file
    out_file = tmp_path / "report.json"
    rc_json = cli_main(
        [str(repo_dir), "--change", "Modify AuthService", "--format", "json", "--output", str(out_file)]
    )
    capsys.readouterr()
    assert rc_json == 0
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["analysis_status"] == "complete"
    assert loaded["repository"]["repo_name"] == "auth_app"

    # Ambiguous query -> exit 2
    rc_amb = cli_main([str(repo_dir), "--change", "Update payment handling"])
    out_amb = capsys.readouterr().out
    assert rc_amb == 2
    assert "needs_clarification" in out_amb

    # Invalid repo -> exit 1
    rc_err = cli_main([str(tmp_path / "missing_repo"), "--change", "Modify AuthService"])
    err_txt = capsys.readouterr().err
    assert rc_err == 1
    assert "Error:" in err_txt


def test_static_tie_breaking_priority_precedence_stability_and_disclosure(tmp_path: Path) -> None:
    repo = tmp_path / "tie_app"
    files = {
        "src/main/java/org/app/owner/Owner.java": (
            "package org.app.owner;\npublic class Owner { public void ping() {} }\n"
        ),
        "src/main/java/org/app/owner/OwnerController.java": (
            "package org.app.owner;\n"
            "public class OwnerController { public Owner show(Owner o) { return o; } }\n"
        ),
        # 1. Annotation-linked test (mirrors OwnerController via @WebMvcTest) -> MUST outrank target mirror `OwnerTests`!
        "src/test/java/org/app/owner/OwnerControllerTests.java": (
            "package org.app.owner;\n"
            "import org.junit.jupiter.api.Test;\n"
            "import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;\n"
            "@WebMvcTest(OwnerController.class)\n"
            "public class OwnerControllerTests { @Test void ok() { Owner o = new Owner(); } }\n"
        ),
        # 2. Target mirror (no annotation) -> ranks behind annotation-linked test
        "src/test/java/org/app/owner/OwnerTests.java": (
            "package org.app.owner;\nimport org.junit.jupiter.api.Test;\n"
            "public class OwnerTests { @Test void ok() { Owner o = new Owner(); } }\n"
        ),
        # 3. Same package, no mirror, no annotation
        "src/test/java/org/app/owner/ZebraSamePkgTests.java": (
            "package org.app.owner;\nimport org.junit.jupiter.api.Test;\n"
            "public class ZebraSamePkgTests { @Test void ok() { Owner o = new Owner(); } }\n"
        ),
        # 4. Different package, no mirror, uppercase root name that used to beat lowercase `owner.*` in ASCII
        "src/test/java/org/app/AppAlphaTests.java": (
            "package org.app;\nimport org.junit.jupiter.api.Test;\n"
            "import org.app.owner.Owner;\n"
            "public class AppAlphaTests { @Test void ok() { Owner o = new Owner(); } }\n"
        ),
        # 5. Case-insensitive fallback peer in another package (`BetaOtherTests` > `AppAlphaTests`)
        "src/test/java/org/app/other/BetaOtherTests.java": (
            "package org.app.other;\nimport org.junit.jupiter.api.Test;\n"
            "import org.app.owner.Owner;\n"
            "public class BetaOtherTests { @Test void ok() { Owner o = new Owner(); } }\n"
        ),
        # 6. Hop-2 test referencing OwnerController (must NEVER overtake hop-1 tests!)
        "src/test/java/org/app/owner/Hop2ControllerUserTests.java": (
            "package org.app.owner;\nimport org.junit.jupiter.api.Test;\n"
            "import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;\n"
            "@WebMvcTest(OwnerController.class)\n"
            "public class Hop2ControllerUserTests { @Test void ok() { OwnerController c = null; } }\n"
        ),
    }
    for rel, content in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    analysis = analyze_repository(repo)
    plan1 = plan_change_impact(
        analysis,
        "Modify Owner",
        target_classes=("org.app.owner.Owner",),
        max_hops=2,
    )
    plan2 = plan_change_impact(
        analysis,
        "Modify Owner",
        target_classes=("org.app.owner.Owner",),
        max_hops=2,
    )
    names1 = [r.test_name for r in plan1.recommended_tests]
    names2 = [r.test_name for r in plan2.recommended_tests]
    assert names1 == names2  # deterministic across repeated runs
    assert names1 == [
        "org.app.owner.OwnerControllerTests",      # hop 1, rule 1: test_annotation (+ mirror + same pkg)
        "org.app.owner.OwnerTests",                # hop 1, rule 2: mirrors impacted prod (+ same pkg)
        "org.app.owner.ZebraSamePkgTests",         # hop 1, rule 3: same package
        "org.app.AppAlphaTests",                   # hop 1, rule 4: case-insensitive name ('a' < 'b')
        "org.app.other.BetaOtherTests",            # hop 1, rule 4: case-insensitive name
        "org.app.owner.Hop2ControllerUserTests",   # hop 2 stays strictly below ALL hop-1 tests!
    ]

    # Tie metadata, no artificial confidence, and non-probability disclosure note
    first = plan1.recommended_tests[0]
    assert first.explanation.confidence is None
    assert first.explanation.signal_breakdown["tie_group_size"] == 5
    assert "test_annotation_link" in first.explanation.signal_breakdown["tie_break_basis"]
    assert plan1.recommended_tests[5].distance == 2
    assert plan1.recommended_tests[5].explanation.signal_breakdown["tie_group_size"] == 1
    assert any(
        "NOT a measured probability of catching bugs" in note
        for note in plan1.test_mapping_notes
    )


