"""Route-level tests for the Python exception-handler audit."""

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


def test_exceptions_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", "def run():\n    try:\n        work()\n    except Exception:\n        pass\n")
    _write(repo, "clean.py", "def safe():\n    try:\n        work()\n    except ValueError:\n        raise\n")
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
        response = client.get("/api/project/p1/exceptions")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"] == {
            "python_files": 3,
            "files_analyzed": 2,
            "handlers": 2,
            "flagged": 1,
            "bare": 0,
            "broad": 1,
            "pass_only": 1,
            "parse_errors": 1,
        }
        assert body["findings"] == [{
            "path": "app.py",
            "line": 4,
            "exception": "Exception",
            "kinds": ["broad", "pass-only"],
        }]
        assert body["parse_errors"][0]["path"] == "broken.py"
        assert "2 of 3 files" in body["partial_coverage"]
        assert "could not be parsed" in body["partial_coverage"]
        assert client.get("/api/project/nope/exceptions").status_code == 404
