"""Route-level tests for the unused-deps report."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # TestClient dependency

from fastapi.testclient import TestClient

from repowiki.core.cache import Cache
from repowiki.core.models import ProjectContext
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


def _seed(monkeypatch, root, project_id="p1"):
    files = scan_directory(str(root))
    project = ProjectContext(name="demo", root=str(root), files=files, coverage=None)
    monkeypatch.setitem(app_module._projects, project_id, {
        "info": ProjectInfo(id=project_id, name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })


def test_unused_deps_route_serves_runtime_and_dev_reports(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "pyproject.toml", '[project]\ndependencies = ["click>=8", "requests>=2"]\n')
    _write(repo, "package.json", json.dumps({
        "dependencies": {"react": "^18"}, "devDependencies": {"vite": "^5"},
    }))
    _write(repo, "app.py", "import click\n")
    _write(repo, "web/app.js", "import React from 'react';\n")
    _seed(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        runtime = client.get("/api/project/p1/unused-deps")
        assert runtime.status_code == 200
        body = runtime.json()
        assert body["root"] == "demo"
        assert body["include_dev"] is False
        assert [entry["name"] for entry in body["unused"]] == ["requests"]
        assert body["counts"]["considered"] == 3

        with_dev = client.get("/api/project/p1/unused-deps?include_dev=true")
        assert with_dev.status_code == 200
        names = {(entry["group"], entry["name"]) for entry in with_dev.json()["unused"]}
        assert names == {("project", "requests"), ("devDependencies", "vite")}

        assert client.get("/api/project/nope/unused-deps").status_code == 404


def test_unused_deps_route_marks_partial_coverage(monkeypatch, tmp_path):
    from repowiki.core.models import ScanReport

    repo = tmp_path / "repo"
    _write(repo, "pyproject.toml", '[project]\ndependencies = ["click>=8"]\n')
    _write(repo, "app.py", "import click\n")
    files = scan_directory(str(repo))
    project = ProjectContext(
        name="demo", root=str(repo), files=files,
        coverage=ScanReport(candidates=2, kept=1),
    )
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/unused-deps").json()
    assert body["unused"] == []
    assert "1 of 2 files" in body["partial_coverage"]
