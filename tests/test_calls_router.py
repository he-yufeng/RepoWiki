"""Route-level tests for direct static caller and callee relationships."""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from repowiki.core.cache import Cache
from repowiki.core.graph import DependencyGraph
from repowiki.core.models import FileInfo, ProjectContext, ProjectOverview, WikiData
from repowiki.core.wiki_builder import WikiBuilder
from repowiki.server import app as app_module
from repowiki.server.models import ProjectInfo


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))
    return TestClient(app_module.create_app(static_dir=tmp_path / "missing"))


def _seed_project(monkeypatch, tmp_path):
    project = ProjectContext(
        name="demo",
        root=str(tmp_path),
        files=[
            FileInfo(
                path="alpha/core.py",
                size=80,
                language="python",
                lines=4,
                content="def helper():\n    return 1\n\ndef caller():\n    return helper()\n",
            ),
            FileInfo(
                path="beta/runner.py",
                size=60,
                language="python",
                lines=2,
                content="from alpha.core import caller\n\ndef run_beta():\n    return caller()\n",
            ),
            FileInfo(
                path="gamma/duplicate.py",
                size=20,
                language="python",
                lines=1,
                content="def caller():\n    return 2\n",
            ),
        ],
    )
    graph = DependencyGraph.build_from_project(project)
    wiki = WikiBuilder().build(project, WikiData(overview=ProjectOverview(name="demo")), graph)
    monkeypatch.setitem(
        app_module._projects,
        "p1",
        {
            "info": ProjectInfo(id="p1", name="demo", status="done"),
            "wiki": wiki,
            "project": project,
            "progress": [],
        },
    )


def test_calls_endpoint_returns_direct_neighbors_in_both_directions(monkeypatch, tmp_path):
    _seed_project(monkeypatch, tmp_path)

    with _client(monkeypatch, tmp_path) as client:
        caller = client.get("/api/project/p1/calls", params={"symbol": "alpha/core.py:caller"})
        callee = client.get("/api/project/p1/calls", params={"symbol": "helper"})
        missing = client.get("/api/project/p1/calls", params={"symbol": "missing"})
        missing_project = client.get("/api/project/p2/calls", params={"symbol": "caller"})

    assert caller.json() == {
        "symbol": "alpha/core.py:caller",
        "callers": ["beta/runner.py:run_beta"],
        "callees": ["alpha/core.py:helper"],
    }
    assert callee.json()["callers"] == ["alpha/core.py:caller"]
    assert callee.json()["callees"] == []
    assert "not found" in missing.json()["error"]
    assert "error" in missing_project.json()


def test_calls_endpoint_rejects_ambiguous_short_names(monkeypatch, tmp_path):
    _seed_project(monkeypatch, tmp_path)

    with _client(monkeypatch, tmp_path) as client:
        response = client.get("/api/project/p1/calls", params={"symbol": "caller"})

    body = response.json()
    assert "ambiguous" in body["error"]
    assert body["candidates"] == ["alpha/core.py:caller", "gamma/duplicate.py:caller"]
