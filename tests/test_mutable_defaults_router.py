"""Route-level tests for the mutable default argument audit."""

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


def test_mutable_defaults_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "app.py", "from collections import deque\n\ndef f(a=[], *, b={}, c=deque()):\n    return a\n")
    _write(repo, "web/app.ts", "export const value = 1;\n")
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
        response = client.get("/api/project/p1/mutable-defaults")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"]["findings"] == 3
        assert body["counts"]["kinds"] == {
            "list": 1,
            "dict": 1,
            "set": 0,
            "bytearray": 0,
            "deque": 1,
            "defaultdict": 0,
            "ordereddict": 0,
            "counter": 0,
        }
        assert [
            (item["path"], item["line"], item["function"], item["argument"], item["kind"])
            for item in body["findings"]
        ] == [
            ("app.py", 3, "f", "a", "list"),
            ("app.py", 3, "f", "b", "dict"),
            ("app.py", 3, "f", "c", "deque"),
        ]
        assert "3 of 4 files" in body["partial_coverage"]
        assert "1 Python file(s) could not be parsed" in body["partial_coverage"]
        assert client.get("/api/project/nope/mutable-defaults").status_code == 404
