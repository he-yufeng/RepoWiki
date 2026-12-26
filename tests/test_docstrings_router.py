"""Route-level tests for the docstring coverage report."""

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


def test_docstrings_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", '"""Module."""\n\n\nclass Runner:\n    def run(self):\n        pass\n')
    _write(repo, "broken.py", "def broken(:\n")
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
        response = client.get("/api/project/p1/docstrings")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"]["python_files"] == 2
        assert body["counts"]["files_analyzed"] == 1
        assert body["counts"]["missing"] == 2
        assert body["missing"] == [
            {"path": "app.py", "kind": "class", "name": "Runner", "line": 4},
            {"path": "app.py", "kind": "method", "name": "Runner.run", "line": 5},
        ]
        assert body["parse_errors"][0]["path"] == "broken.py"
        assert "2 of 3 files" in body["partial_coverage"]
        assert "could not be parsed" in body["partial_coverage"]
        assert client.get("/api/project/nope/docstrings").status_code == 404
