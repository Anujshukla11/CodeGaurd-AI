"""API, browser-asset, and ZIP-security tests for CodeGuard AI local web backend (M2)."""

from __future__ import annotations

import io
from pathlib import Path
import stat
import zipfile

from fastapi.testclient import TestClient
import pytest

from backend.app import app
from backend.zip_safety import (
    ZipLimitError,
    ZipSecurityError,
    safe_extract_zip,
)
from change_planner.tests.test_change_planner import _create_sample_git_repo

client = TestClient(app)


def _zip_dir_bytes(repo_dir: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(repo_dir.rglob("*")):
            if p.is_file() and ".git" not in p.parts:
                zf.write(p, arcname=f"{repo_dir.name}/{p.relative_to(repo_dir).as_posix()}")
    return buf.getvalue()


def test_health_and_static_index_served() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["mode"] == "deterministic_offline"

    idx = client.get("/")
    assert idx.status_code == 200
    assert "CodeGuard AI" in idx.text
    assert "/static/app.js" in idx.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200


def test_analyze_path_plan_override_graph_and_report_download(tmp_path: Path) -> None:
    repo_dir = _create_sample_git_repo(tmp_path)
    res = client.post("/api/analyze/path", json={"repo_path": str(repo_dir)})
    assert res.status_code == 200
    body = res.json()
    sid = body["session_id"]
    assert body["repo_name"] == "auth_app"
    assert body["is_git_repo"] is True
    assert body["graph"]["nodes"]
    assert body["graph"]["co_change_edges"]

    # Graph endpoint matches
    g = client.get(f"/api/sessions/{sid}/graph")
    assert g.status_code == 200
    assert len(g.json()["nodes"]) == 9

    # Matched plan separating syntax_direct and historical_cochange
    p_ok = client.post(
        f"/api/sessions/{sid}/plan",
        json={"change": "Modify the authentication logic in AuthService", "max_hops": 2},
    )
    assert p_ok.status_code == 200
    pb = p_ok.json()
    assert pb["analysis_status"] == "complete"
    assert "com.app.web.AuthController" in {i["qualified_name"] for i in pb["syntax_direct_impacts"]}
    assert "com.app.audit.AuditBanner" in {c["qualified_name"] for c in pb["historical_co_change"]}
    assert "com.app.audit.AuditBanner" not in {i["qualified_name"] for i in pb["syntax_direct_impacts"]}
    assert pb["recommended_tests"][0]["test_name"] == "com.app.auth.AuthServiceTest"
    assert "## 4. Historical Git Co-Change Evidence" in pb["markdown_report"]

    # Ambiguous / weak query -> needs_clarification, then explicit override succeeds
    p_weak = client.post(f"/api/sessions/{sid}/plan", json={"change": "Update payment handling"})
    assert p_weak.status_code == 200
    assert p_weak.json()["analysis_status"] == "needs_clarification"
    p_ovr = client.post(
        f"/api/sessions/{sid}/plan",
        json={"change": "Update payment handling", "target_classes": ["com.app.billing.PaymentProcessor"]},
    )
    assert p_ovr.status_code == 200
    assert p_ovr.json()["analysis_status"] == "complete"

    # Markdown & JSON report downloads
    dl_md = client.post(
        f"/api/sessions/{sid}/report",
        json={"change": "Modify AuthService", "format": "markdown"},
    )
    assert dl_md.status_code == 200
    assert "text/markdown" in dl_md.headers["content-type"]
    assert "attachment;" in dl_md.headers["content-disposition"]

    dl_json = client.post(
        f"/api/sessions/{sid}/report",
        json={"change": "Modify AuthService", "format": "json"},
    )
    assert dl_json.status_code == 200
    assert dl_json.json()["analysis_status"] == "complete"


def test_invalid_paths_and_unknown_session_return_honest_errors(tmp_path: Path) -> None:
    assert client.post("/api/analyze/path", json={"repo_path": str(tmp_path / "missing")}).status_code == 404
    non_java = tmp_path / "py_only"
    non_java.mkdir()
    (non_java / "a.py").write_text("print(1)\n", encoding="utf-8")
    assert client.post("/api/analyze/path", json={"repo_path": str(non_java)}).status_code == 400
    assert client.get("/api/sessions/doesnotexist/graph").status_code == 404
    assert client.post("/api/sessions/doesnotexist/plan", json={"change": "Modify Foo"}).status_code == 404


def test_upload_valid_zip_and_reject_unsafe_archives(tmp_path: Path) -> None:
    repo_dir = _create_sample_git_repo(tmp_path)
    good_zip = _zip_dir_bytes(repo_dir)
    res = client.post(
        "/api/analyze/upload",
        files={"file": ("auth_app.zip", good_zip, "application/zip")},
    )
    assert res.status_code == 200
    assert res.json()["summary"]["num_prod_classes"] == 6
    assert res.json()["is_git_repo"] is False  # `.git` intentionally excluded from ZIP

    # Non-zip filename rejected
    r_ext = client.post("/api/analyze/upload", files={"file": ("bad.txt", b"hi", "text/plain")})
    assert r_ext.status_code == 400

    # Corrupt zip rejected
    r_bad = client.post("/api/analyze/upload", files={"file": ("corrupt.zip", b"not-a-zip", "application/zip")})
    assert r_bad.status_code == 400

    # Path traversal rejected
    trav_buf = io.BytesIO()
    with zipfile.ZipFile(trav_buf, "w") as zf:
        zf.writestr("../escape.java", "public class Escape {}")
    r_trav = client.post(
        "/api/analyze/upload",
        files={"file": ("trav.zip", trav_buf.getvalue(), "application/zip")},
    )
    assert r_trav.status_code == 400
    assert "traversal" in r_trav.json()["detail"].lower()


def test_zip_safety_unit_limits_symlinks_and_windows_paths(tmp_path: Path) -> None:
    # Absolute POSIX & Windows drive paths
    for bad_name in ("/etc/passwd", "C:/Windows/evil.java", "sub\\..\\escape.java"):
        zp = tmp_path / "bad.zip"
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr(bad_name, "x")
        with pytest.raises(ZipSecurityError):
            safe_extract_zip(zp, tmp_path / "out_bad")

    # Symlink entry rejected
    sym_zp = tmp_path / "sym.zip"
    with zipfile.ZipFile(sym_zp, "w") as zf:
        zi = zipfile.ZipInfo("link.java")
        zi.create_system = 3  # Unix
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")
    with pytest.raises(ZipSecurityError, match="symlink"):
        safe_extract_zip(sym_zp, tmp_path / "out_sym")

    # Entry count cap enforced
    many_zp = tmp_path / "many.zip"
    with zipfile.ZipFile(many_zp, "w") as zf:
        for i in range(10):
            zf.writestr(f"C{i}.java", f"public class C{i} {{}}")
    with pytest.raises(ZipLimitError, match="entries"):
        safe_extract_zip(many_zp, tmp_path / "out_many", max_entries=5)

    # Uncompressed size cap enforced
    big_zp = tmp_path / "big.zip"
    with zipfile.ZipFile(big_zp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Big.java", "a" * 5000)
    with pytest.raises(ZipLimitError, match="limit"):
        safe_extract_zip(big_zp, tmp_path / "out_big", max_uncompressed_bytes=1000)

