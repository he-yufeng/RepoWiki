"""Route-level tests for the hardcoded-secret pattern audit."""

from __future__ import annotations

import json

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


def test_secrets_route_serves_report_and_partial_coverage(monkeypatch, tmp_path):
    token = "ghp_" + "".join(chr(65 + index % 26) for index in range(36))
    repo = tmp_path / "repo"
    _write(repo, "app.py", f"token = 'placeholder-token'\ngithub = '{token}'\n")
    _write(repo, "clean.py", "value = 1\n")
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
        response = client.get("/api/project/p1/secrets")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["counts"]["findings"] == 1
        assert body["counts"]["kinds"]["github-token"] == 1
        assert body["findings"] == [{
            "path": "app.py",
            "line": 2,
            "column": 11,
            "kind": "github-token",
            "identifier": None,
        }]
        assert "2 of 3 files" in body["partial_coverage"]
        assert token not in json.dumps(body)
        assert client.get("/api/project/nope/secrets").status_code == 404
