"""Route-level tests for the environment-variable report."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from repowiki.core.cache import Cache
from repowiki.core.models import ProjectContext, ScanReport
from repowiki.core.scanner import scan_directory
from repowiki.server import app as app_module
from repowiki.server.models import ProjectInfo


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))
    return TestClient(app_module.create_app(static_dir=tmp_path / "missing"))


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_env_vars_route_serves_grouped_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", 'import os\nos.getenv("SHARED")\n')
    _write(repo, "web/main.ts", "process.env.SHARED;\nprocess.env.VITE_FLAG;\n")
    files = scan_directory(str(repo))
    project = ProjectContext(
        name="demo", root=str(repo), files=files, coverage=ScanReport(candidates=3, kept=2)
    )
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })

    with _client(monkeypatch, tmp_path) as client:
        response = client.get("/api/project/p1/env-vars")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert [entry["name"] for entry in body["variables"]] == ["SHARED", "VITE_FLAG"]
        assert body["variables"][0]["usages"] == [
            {"path": "app.py", "line": 2, "language": "python", "source": 'os.getenv("SHARED")'},
            {"path": "web/main.ts", "line": 1, "language": "typescript", "source": "process.env.SHARED;"},
        ]
        assert body["counts"]["variables"] == 2 and body["counts"]["usages"] == 3
        assert "2 of 3 files" in body["partial_coverage"]
        assert client.get("/api/project/nope/env-vars").status_code == 404
