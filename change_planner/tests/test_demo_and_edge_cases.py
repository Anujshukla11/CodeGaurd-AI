"""Demo repository workflow tests and malformed/unsupported Java edge-case tests (M3)."""

from __future__ import annotations

import io
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.app import app
from change_planner import (
    analyze_repository,
    plan_change_impact,
    render_markdown_report,
)

DEMO_APP_DIR = Path(__file__).resolve().parent.parent.parent / "demo" / "sample_java_app"
client = TestClient(app)


def _zip_folder_bytes(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=f"{folder.name}/{p.relative_to(folder).as_posix()}")
    return buf.getvalue()


def test_demo_sample_java_app_full_workflow_and_hop_depth() -> None:
    assert DEMO_APP_DIR.is_dir()
    analysis = analyze_repository(DEMO_APP_DIR)
    assert analysis.is_git_repo is False  # No nested .git inside repo
    assert analysis.summary["num_prod_classes"] == 10
    assert analysis.summary["num_test_classes"] == 5
    assert analysis.parse_error_files == ()
    assert any("not a Git repository" in w for w in analysis.warnings)

    # 1. AuthService change @ max_hops=2
    plan2 = plan_change_impact(analysis, "Modify token verification in AuthService", max_hops=2)
    assert plan2.analysis_status == "complete"
    assert [t.qualified_name for t in plan2.direct_targets] == ["com.shop.auth.AuthService"]
    syn2 = {i.qualified_name for i in plan2.syntax_direct_impacts}
    assert "com.shop.auth.AuthController" in syn2
    assert "com.shop.order.OrderService" in syn2
    rec2 = {r.test_name for r in plan2.recommended_tests}
    assert "com.shop.auth.AuthServiceTest" in rec2
    assert "com.shop.auth.AuthControllerTest" in rec2
    assert "com.shop.payment.PaymentProcessorTest" not in rec2

    # 2. Expanding to max_hops=3 captures OrderServiceTest downstream
    plan3 = plan_change_impact(analysis, "Modify token verification in AuthService", max_hops=3)
    rec3 = {r.test_name for r in plan3.recommended_tests}
    assert "com.shop.order.OrderServiceTest" in rec3
    assert "com.shop.payment.PaymentProcessorTest" not in rec3

    # 3. Interface contract change traces JwtTokenProvider & AuthService
    plan_iface = plan_change_impact(analysis, "Update TokenProvider interface", max_hops=2)
    assert plan_iface.analysis_status == "complete"
    iface_syn = {i.qualified_name for i in plan_iface.syntax_direct_impacts}
    assert "com.shop.auth.JwtTokenProvider" in iface_syn
    assert "com.shop.auth.AuthService" in iface_syn
    # Regression: syntax_direct test recommendations must follow syntax_direct edges,
    # never an inferred_heuristic shortcut mislabeled as "Direct syntax dependency".
    cg = analysis.arch_graph.class_graph
    for rec in plan_iface.recommended_tests:
        if rec.provenance == "syntax_direct":
            assert len(rec.dependency_path) >= 2
            for u, v in zip(rec.dependency_path, rec.dependency_path[1:]):
                assert cg[v][u].get("provenance") == "syntax_direct", (
                    f"{rec.test_name} used non-syntax edge {v}->{u}: {cg[v][u]}"
                )
    jwt_test_rec = next(r for r in plan_iface.recommended_tests if r.test_name == "com.shop.auth.JwtTokenProviderTest")
    assert jwt_test_rec.dependency_path == (
        "com.shop.auth.TokenProvider",
        "com.shop.auth.JwtTokenProvider",
        "com.shop.auth.JwtTokenProviderTest",
    )
    assert jwt_test_rec.distance == 2

    # 4. Ambiguous payment request refuses to guess; explicit override succeeds
    p_amb = plan_change_impact(analysis, "Update payment handling")
    assert p_amb.analysis_status == "needs_clarification"
    assert {c.simple_name for c in p_amb.match_result.candidates[:2]} == {"PaymentProcessor", "PaymentValidator"}

    p_ovr = plan_change_impact(
        analysis,
        "Update payment handling",
        target_classes=("com.shop.payment.PaymentProcessor",),
    )
    assert p_ovr.analysis_status == "complete"
    assert p_ovr.target_source == "explicit_override"
    assert "com.shop.payment.PaymentProcessorTest" in {r.test_name for r in p_ovr.recommended_tests}

    md = render_markdown_report(plan2, analysis)
    assert "## 1. Directly Targeted Components" in md
    assert "does NOT guarantee" in md


def test_demo_sample_java_app_via_api_zip_upload() -> None:
    payload = _zip_folder_bytes(DEMO_APP_DIR)
    res = client.post(
        "/api/analyze/upload",
        files={"file": ("sample_java_app.zip", payload, "application/zip")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["repo_name"] == "sample_java_app"
    assert body["summary"]["num_prod_classes"] == 10
    assert body["summary"]["num_test_classes"] == 5

    sid = body["session_id"]
    p = client.post(f"/api/sessions/{sid}/plan", json={"change": "Modify AuthService", "max_hops": 2})
    assert p.status_code == 200
    assert p.json()["analysis_status"] == "complete"


def test_edge_cases_empty_non_utf8_records_enums_ignored_dirs_and_truncation(tmp_path: Path) -> None:
    # 1. Empty directory
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="No Java"):
        analyze_repository(empty)

    # 2. Kotlin/other-language-only project
    kt = tmp_path / "kotlin_app"
    kt.mkdir()
    (kt / "Main.kt").write_text("fun main() {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="No Java"):
        analyze_repository(kt)

    # 3. Ignored build directories (target/, build/, node_modules/) must NOT be scanned
    ign = tmp_path / "ignored_only"
    for d in ("target", "build", "node_modules"):
        p = ign / d
        p.mkdir(parents=True)
        (p / "Generated.java").write_text("public class Generated {}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="No Java"):
        analyze_repository(ign)

    # 4. Non-UTF-8 bytes, enum, record, empty comment-only file, annotation, and malformed syntax
    mixed = tmp_path / "mixed_java"
    mixed.mkdir()
    (mixed / "Status.java").write_text("package m;\npublic enum Status { OK, FAIL; }\n", encoding="utf-8")
    (mixed / "Pair.java").write_text("package m;\npublic record Pair<A, B>(A first, B second) {}\n", encoding="utf-8")
    (mixed / "package-info.java").write_text("/** Package docs only. */\npackage m;\n", encoding="utf-8")
    (mixed / "Marker.java").write_text("package m;\npublic @interface Marker {}\n", encoding="utf-8")
    (mixed / "Latin1.java").write_bytes(b"package m;\n// caf\xe9 comment\npublic class Latin1 { public void run() {} }\n")
    (mixed / "Broken.java").write_text("package m;\npublic class Broken { void x( { }\n", encoding="utf-8")
    (mixed / "Empty.java").write_text("", encoding="utf-8")

    analysis = analyze_repository(mixed)
    assert "Broken.java" in analysis.parse_error_files
    assert "m.Status" in analysis.class_to_file
    assert "m.Pair" in analysis.class_to_file
    assert "m.Latin1" in analysis.class_to_file
    assert any("parse errors" in w for w in analysis.warnings)

    # 5. Test-only repository (0 prod classes) must analyze cleanly without crash
    to = tmp_path / "tests_only"
    to.mkdir()
    (to / "OnlyTest.java").write_text(
        "import org.junit.jupiter.api.Test;\npublic class OnlyTest { @Test void ok() {} }\n",
        encoding="utf-8",
    )
    a_to = analyze_repository(to)
    assert a_to.summary["num_prod_classes"] == 0
    assert a_to.summary["num_test_classes"] == 1

    # 6. `max_files` truncation emits honest warning
    trunc = analyze_repository(DEMO_APP_DIR, max_files=3)
    assert trunc.java_files_found == 3
    assert any("analyzed the first 3 files" in w for w in trunc.warnings)

