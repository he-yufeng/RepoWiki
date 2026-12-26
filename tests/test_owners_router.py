"""Route-level tests for the owners report."""

from __future__ import annotations

import os
import subprocess

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from repowiki.core.cache import Cache
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.server import app as app_module
from repowiki.server.models import ProjectInfo


def _client(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))
    return TestClient(app_module.create_app(static_dir=tmp_path / "missing"))


def _commit(repo, message, author):
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": author,
        "GIT_AUTHOR_EMAIL": f"{author.lower()}@example.com",
        "GIT_COMMITTER_NAME": author,
        "GIT_COMMITTER_EMAIL": f"{author.lower()}@example.com",
    }
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )


def _seed(monkeypatch, repo, project_id="p1"):
    files = scan_directory(str(repo))
    project = ProjectContext(name="demo", root=str(repo), files=files, coverage=None)
    monkeypatch.setitem(app_module._projects, project_id, {
        "info": ProjectInfo(id=project_id, name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })


def _make_git_repo(repo):
    repo.mkdir()
    subprocess.run(
        ["git", "init", "-b", "main", str(repo)], check=True, capture_output=True
    )
    (repo / "core.py").write_text("value = 1\n", encoding="utf-8")
    _commit(repo, "base", "Alice")
    (repo / "core.py").write_text("value = 1\nmore = 2\n", encoding="utf-8")
    _commit(repo, "more", "Bob")


def test_owners_route_serves_ranked_files_and_rejects_bad_params(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _seed(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        response = client.get("/api/project/p1/owners?limit=5&per_file=2")
        assert response.status_code == 200
        body = response.json()
        assert body["root"] == "demo"
        assert body["available"] is True and body["commits"] == 2
        assert body["files"][0]["path"] == "core.py"
        assert body["files"][0]["commits"] == 2
        assert [owner["name"] for owner in body["files"][0]["owners"]] == ["Alice", "Bob"]
        assert body["authors"] == [
            {"name": "Alice", "commits": 1},
            {"name": "Bob", "commits": 1},
        ]

        assert client.get("/api/project/p1/owners?limit=0").status_code == 400
        assert client.get("/api/project/p1/owners?per_file=11").status_code == 400
        bad_since = client.get("/api/project/p1/owners?since=nonsense")
        assert bad_since.status_code == 400
        assert "invalid since value" in bad_since.json()["error"]
        assert client.get("/api/project/nope/owners").status_code == 404


def test_owners_route_marks_partial_coverage(monkeypatch, tmp_path):
    from repowiki.core.models import ScanReport

    repo = tmp_path / "repo"
    _make_git_repo(repo)
    files = scan_directory(str(repo))
    project = ProjectContext(
        name="demo",
        root=str(repo),
        files=files,
        coverage=ScanReport(candidates=2, kept=1),
    )
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/owners").json()
    assert body["files"][0]["path"] == "core.py"
    assert "1 of 2 files" in body["partial_coverage"]
