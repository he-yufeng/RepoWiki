"""Route-level tests for the identity-comparison audit."""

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


def test_identity_comparisons_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", 'mode is "ready"\nport is not 8080\nvalue is None\n')
    _write(repo, "tools/run.py", "value is f'id-{value}'\n")
    _write(repo, "broken.py", "def broken(:\n")
    files = scan_directory(str(repo))
    project = ProjectContext(
        name="demo", root=str(repo), files=files, coverage=ScanReport(candidates=4, kept=3)
    )
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })

    with _client(monkeypatch, tmp_path) as client:
        response = client.get("/api/project/p1/identity-comparisons")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"]["findings"] == 3
        assert body["counts"]["kinds"] == {
            "string": 2, "bytes": 0, "number": 1, "container": 0, "constant": 0,
        }
        assert body["findings"] == [
            {"path": "app.py", "line": 1, "column": 1, "operator": "is", "kind": "string"},
            {"path": "app.py", "line": 2, "column": 1, "operator": "is not", "kind": "number"},
            {"path": "tools/run.py", "line": 1, "column": 1, "operator": "is", "kind": "string"},
        ]
        assert "3 of 4 files" in body["partial_coverage"]
        assert "1 Python file(s) could not be parsed" in body["partial_coverage"]
        assert client.get("/api/project/nope/identity-comparisons").status_code == 404
