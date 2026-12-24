"""Thin FastAPI backend reusing `change_planner` directly (no duplicated logic).

Security defaults:
- Binds strictly to `127.0.0.1` via `python -m backend`.
- Zero wildcard CORS (`*`).
- Hard ZIP upload size, uncompressed size, entry-count, symlink, and path-traversal guards.
- In-memory LRU session store (capped at 5 sessions) cleaning up extracted temp dirs automatically.
"""

from __future__ import annotations

import atexit
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
import shutil
import tempfile
import threading
import uuid

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.zip_safety import (
    MAX_UPLOAD_BYTES,
    ZipLimitError,
    ZipSecurityError,
    safe_extract_zip,
)
from change_planner import (
    RepositoryAnalysis,
    analyze_repository,
    plan_change_impact,
    plan_to_dict,
    render_markdown_report,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_SESSIONS = 5
_UPLOAD_CHUNK = 65536


class AnalyzePathRequest(BaseModel):
    repo_path: str = Field(..., min_length=1, description="Local path to a Java repository directory.")
    max_files: int = Field(default=2000, ge=1, le=5000)
    include_wildcard_imports: bool = False


class PlanRequest(BaseModel):
    change: str = Field(..., min_length=1, max_length=2000, description="Planned change description.")
    target_classes: list[str] | None = None
    max_hops: int = Field(default=2, ge=0, le=6)
    include_inferred: bool = True


class ReportRequest(PlanRequest):
    format: str = Field(default="markdown", pattern="^(markdown|json)$")


@dataclass
class _SessionEntry:
    session_id: str
    analysis: RepositoryAnalysis
    temp_dir: Path | None = None


class _SessionStore:
    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self._max = max_sessions
        self._lock = threading.Lock()
        self._items: OrderedDict[str, _SessionEntry] = OrderedDict()

    def put(self, analysis: RepositoryAnalysis, temp_dir: Path | None = None) -> str:
        sid = uuid.uuid4().hex[:12]
        to_clean: list[Path] = []
        with self._lock:
            self._items[sid] = _SessionEntry(session_id=sid, analysis=analysis, temp_dir=temp_dir)
            self._items.move_to_end(sid)
            while len(self._items) > self._max:
                _, evicted = self._items.popitem(last=False)
                if evicted.temp_dir is not None:
                    to_clean.append(evicted.temp_dir)
        for d in to_clean:
            shutil.rmtree(d, ignore_errors=True)
        return sid

    def get(self, session_id: str) -> _SessionEntry:
        with self._lock:
            entry = self._items.get(session_id)
            if entry is None:
                raise HTTPException(
                    status_code=404,
                    detail="Analysis session not found or expired. Please analyze the repository again.",
                )
            self._items.move_to_end(session_id)
            return entry

    def cleanup_all(self) -> None:
        with self._lock:
            dirs = [e.temp_dir for e in self._items.values() if e.temp_dir is not None]
            self._items.clear()
        for d in dirs:
            shutil.rmtree(d, ignore_errors=True)


_store = _SessionStore()
atexit.register(_store.cleanup_all)

app = FastAPI(
    title="CodeGuard AI",
    description="Local deterministic Java repository analysis, change-impact, and test-recommendation tool.",
    version="0.1.0",
)

if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _build_graph_payload(analysis: RepositoryAnalysis) -> dict[str, object]:
    """Serialize `ArchitectureGraph` cleanly keeping structural, inferred & co-change separate."""
    cg = analysis.arch_graph.class_graph
    metrics = analysis.component_metrics

    nodes = []
    for qname, ndata in sorted(cg.nodes(data=True)):
        cm = metrics.get(qname)
        nodes.append(
            {
                "id": qname,
                "label": qname.rsplit(".", 1)[-1],
                "package": str(ndata.get("package", "")),
                "file_path": analysis.class_to_file.get(qname, "<unknown>"),
                "is_test": bool(ndata.get("is_test_class")),
                "ca": cm.afferent_coupling if cm is not None else 0,
                "ce": cm.efferent_coupling if cm is not None else 0,
                "methods_count": cm.methods_count if cm is not None else 0,
                "has_direct_test": cm.has_direct_test_link if cm is not None else False,
            }
        )

    edges = []
    for src, dst, edata in sorted(cg.edges(data=True)):
        prov = str(edata.get("provenance", "syntax_direct"))
        if prov == "package_wildcard":
            continue
        edges.append(
            {
                "source": src,
                "target": dst,
                "provenance": prov,
                "layer": str(edata.get("edge_layer", "structural")),
                "edge_types": list(edata.get("edge_types", ())),
                "is_test_edge": bool(edata.get("is_test_edge", False)),
            }
        )

    co_change_edges = []
    for a, b, edata in sorted(analysis.arch_graph.co_change_graph.edges(data=True)):
        co_change_edges.append(
            {
                "source": a,
                "target": b,
                "provenance": "historical_cochange",
                "co_change_count": int(edata.get("co_change_count", 0)),
                "jaccard": float(edata.get("jaccard", 0.0)),
            }
        )

    return {"nodes": nodes, "edges": edges, "co_change_edges": co_change_edges}


def _analysis_response(session_id: str, analysis: RepositoryAnalysis) -> dict[str, object]:
    classes = [
        {
            "qualified_name": qname,
            "simple_name": qname.rsplit(".", 1)[-1],
            "file_path": analysis.class_to_file.get(qname, "<unknown>"),
            "is_test_class": bool(nd.get("is_test_class")),
            "methods_count": int(nd.get("methods_count", 0)),
        }
        for qname, nd in sorted(analysis.arch_graph.class_graph.nodes(data=True))
    ]
    return {
        "session_id": session_id,
        "repo_name": analysis.repo_name,
        "repo_path": analysis.repo_path,
        "is_git_repo": analysis.is_git_repo,
        "java_files_found": analysis.java_files_found,
        "summary": dict(analysis.summary),
        "warnings": list(analysis.warnings),
        "parse_error_files": list(analysis.parse_error_files),
        "unreadable_files": list(analysis.unreadable_files),
        "classes": classes,
        "graph": _build_graph_payload(analysis),
    }


@app.get("/")
def index() -> FileResponse:
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=500, detail="Frontend static assets are missing.")
    return FileResponse(index_file)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": "0.1.0", "mode": "deterministic_offline"}


@app.post("/api/analyze/path")
def analyze_from_path(req: AnalyzePathRequest) -> dict[str, object]:
    raw_path = req.repo_path.strip().strip('"').strip("'")
    if not raw_path:
        raise HTTPException(status_code=400, detail="Repository path cannot be empty.")
    try:
        analysis = analyze_repository(
            raw_path,
            max_files=req.max_files,
            include_wildcard_imports=req.include_wildcard_imports,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (NotADirectoryError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    sid = _store.put(analysis, temp_dir=None)
    return _analysis_response(sid, analysis)


@app.post("/api/analyze/upload")
async def analyze_from_upload(file: UploadFile = File(...)) -> dict[str, object]:
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a .zip archive containing a Java repository.")

    temp_root = Path(tempfile.mkdtemp(prefix="codeguard_upload_"))
    zip_file = temp_root / "upload.zip"
    extract_dir = temp_root / "repo"

    try:
        written = 0
        with zip_file.open("wb") as out:
            while True:
                chunk = await file.read(_UPLOAD_CHUNK)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    raise ZipLimitError(
                        f"Uploaded ZIP exceeds maximum allowed size ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB)."
                    )
                out.write(chunk)
        repo_root = safe_extract_zip(zip_file, extract_dir)
        zip_file.unlink(missing_ok=True)
        analysis = analyze_repository(repo_root)
    except ZipLimitError as exc:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except (ZipSecurityError, ValueError, FileNotFoundError, NotADirectoryError) as exc:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        shutil.rmtree(temp_root, ignore_errors=True)
        raise
    finally:
        await file.close()

    sid = _store.put(analysis, temp_dir=temp_root)
    return _analysis_response(sid, analysis)


@app.get("/api/sessions/{session_id}/graph")
def get_session_graph(session_id: str) -> dict[str, object]:
    entry = _store.get(session_id)
    return _build_graph_payload(entry.analysis)


@app.post("/api/sessions/{session_id}/plan")
def create_plan(session_id: str, req: PlanRequest) -> dict[str, object]:
    entry = _store.get(session_id)
    query = req.change.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Planned change description cannot be empty.")

    overrides = [t.strip() for t in (req.target_classes or []) if t.strip()] or None
    plan = plan_change_impact(
        entry.analysis,
        query,
        target_classes=overrides,
        max_hops=req.max_hops,
        include_inferred=req.include_inferred,
    )
    payload = plan_to_dict(plan, entry.analysis)
    payload["markdown_report"] = render_markdown_report(plan, entry.analysis)
    return payload


@app.post("/api/sessions/{session_id}/report")
def download_report(session_id: str, req: ReportRequest) -> Response:
    entry = _store.get(session_id)
    query = req.change.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Planned change description cannot be empty.")

    overrides = [t.strip() for t in (req.target_classes or []) if t.strip()] or None
    plan = plan_change_impact(
        entry.analysis,
        query,
        target_classes=overrides,
        max_hops=req.max_hops,
        include_inferred=req.include_inferred,
    )
    safe_repo = "".join(ch if (ch.isalnum() or ch in "-_") else "_" for ch in entry.analysis.repo_name)
    if req.format == "json":
        import json

        content = json.dumps(plan_to_dict(plan, entry.analysis), indent=2) + "\n"
        return Response(
            content=content,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="codeguard-{safe_repo}-report.json"'},
        )
    content = render_markdown_report(plan, entry.analysis)
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="codeguard-{safe_repo}-report.md"'},
    )

