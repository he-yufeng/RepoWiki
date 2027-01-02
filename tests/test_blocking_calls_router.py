"""Route-level tests for the blocking-call audit."""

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


def test_blocking_calls_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", "import time\n\nasync def handler():\n    time.sleep(1)\n    return None\n")
    _write(repo, "web/tools.py", 'async def run():\n    subprocess.run(["echo"])\n')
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
        response = client.get("/api/project/p1/blocking-calls")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"]["findings"] == 2
        assert body["counts"]["kinds"] == {
            "sleep": 1, "sync-http": 0, "blocking-subprocess": 1, "blocking-io": 0,
        }
        assert body["findings"] == [
            {"path": "app.py", "line": 4, "column": 5, "kind": "sleep", "function": "handler", "callee": "time.sleep"},
            {"path": "web/tools.py", "line": 2, "column": 5, "kind": "blocking-subprocess", "function": "run", "callee": "subprocess.run"},
        ]
        assert "3 of 4 files" in body["partial_coverage"]
        assert "1 Python file(s) could not be parsed" in body["partial_coverage"]
        assert client.get("/api/project/nope/blocking-calls").status_code == 404
