"""Bounded GitHub commit counts for knowledge-card hotspots."""

from __future__ import annotations

import json
import os
import subprocess

import pytest

from repowiki.core.graph import DependencyGraph
from repowiki.core.models import (
    FileDoc,
    FileInfo,
    ModuleDoc,
    ProjectContext,
    ProjectOverview,
    WikiData,
)
from repowiki.core.wiki_builder import WikiBuilder

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # TestClient dependency

from fastapi.testclient import TestClient

from repowiki.core.cache import Cache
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


def _project(root, files):
    return ProjectContext(
        name="demo",
        root=str(root),
        files=[
            FileInfo(
                path=name,
                size=len(text),
                language="python",
                lines=text.count("\n") + 1,
                content=text,
            )
            for name, text in files.items()
        ],
    )


def _wiki_for(project, modules):
    graph = DependencyGraph.build_from_project(project)
    data = WikiData(
        overview=ProjectOverview(name="demo"),
        modules=[
            ModuleDoc(
                name=name,
                purpose=f"{name} package",
                files=[FileDoc(path=path, purpose="") for path in paths],
            )
            for name, paths in modules.items()
        ],
    )
    return WikiBuilder().build(project, data, graph)


def _seed(monkeypatch, wiki, project, project_id="p1"):
    monkeypatch.setitem(
        app_module._projects,
        project_id,
        {
            "info": ProjectInfo(id=project_id, name=project.name, status="done"),
            "wiki": wiki,
            "project": project,
            "progress": [],
        },
    )


def _graph_with_edges(paths, edges):
    graph = DependencyGraph()
    for path in paths:
        graph.graph.add_node(path, language="python", lines=1)
    for source, target in edges:
        graph.graph.add_edge(source, target)
    return graph


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _commit(repo, message):
    _git(repo, "add", "-A")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Tester",
        "GIT_AUTHOR_EMAIL": "tester@example.com",
        "GIT_COMMITTER_NAME": "Tester",
        "GIT_COMMITTER_EMAIL": "tester@example.com",
    }
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )


def test_card_hotspot_candidates_round_robin_caps_at_ten_and_prioritizes_importers():
    from repowiki.core.hotspots import card_hotspot_candidates

    alpha = [f"alpha/a{i}.py" for i in range(1, 8)]
    beta = [f"beta/b{i}.py" for i in range(1, 5)]
    gamma = [f"gamma/g{i}.py" for i in range(1, 4)]
    importers = [f"other/o{i}.py" for i in range(1, 10)]
    edges = [
        (importers[i], "alpha/a1.py") for i in range(5)
    ] + [
        (importers[i], "beta/b1.py") for i in range(4)
    ] + [
        (importers[i], "gamma/g1.py") for i in range(3)
    ] + [
        (importers[5], "alpha/a2.py"),
        (importers[6], "alpha/a2.py"),
        (importers[7], "alpha/a3.py"),
        (importers[7], "beta/b2.py"),
        (importers[8], "beta/b2.py"),
        (importers[7], "gamma/g2.py"),
    ]
    graph = _graph_with_edges(alpha + beta + gamma + importers, edges)

    picked = card_hotspot_candidates(graph, ["alpha", "beta", "gamma"])

    assert picked == [
        "alpha/a1.py",
        "beta/b1.py",
        "gamma/g1.py",
        "alpha/a2.py",
        "beta/b2.py",
        "gamma/g2.py",
        "alpha/a3.py",
        "beta/b3.py",
        "gamma/g3.py",
        "alpha/a4.py",
    ]
    assert card_hotspot_candidates(graph, ["alpha", "beta", "gamma"], limit=4) == [
        "alpha/a1.py",
        "beta/b1.py",
        "gamma/g1.py",
        "alpha/a2.py",
    ]
    assert card_hotspot_candidates(graph, ["beta"]) == [
        "beta/b1.py",
        "beta/b2.py",
        "beta/b3.py",
        "beta/b4.py",
    ]


def test_github_card_hotspots_ranks_per_module_and_forwards_token(monkeypatch):
    from repowiki.core.hotspots import github_card_hotspots

    paths = ["alpha/a.py", "alpha/b.py", "alpha/c.py", "alpha/d.py", "beta/e.py"]
    graph = _graph_with_edges(paths, [])
    seen = {}

    def fake_counts(owner, repo, request_paths, **kwargs):
        seen.update(owner=owner, repo=repo, paths=list(request_paths), kwargs=kwargs)
        return {
            "alpha/a.py": 3,
            "alpha/b.py": 8,
            "alpha/c.py": 8,
            "alpha/d.py": 1,
            "beta/e.py": 5,
        }

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)

    fill = github_card_hotspots(graph, ["alpha", "beta"], ("acme", "repo"), token="tok")

    assert seen == {
        "owner": "acme",
        "repo": "repo",
        "paths": ["alpha/a.py", "beta/e.py", "alpha/b.py", "alpha/c.py", "alpha/d.py"],
        "kwargs": {"token": "tok"},
    }
    assert fill is not None
    assert fill.queried_files == 5
    assert fill.hotspots["alpha"] == [
        ("alpha/b.py", 8),
        ("alpha/c.py", 8),
        ("alpha/a.py", 3),
    ]
    assert fill.hotspots["beta"] == [("beta/e.py", 5)]


def test_github_card_hotspots_returns_none_when_a_request_fails(monkeypatch):
    from repowiki.core.hotspots import github_card_hotspots

    graph = _graph_with_edges(["alpha/a.py"], [])
    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", lambda *a, **k: None)

    assert github_card_hotspots(graph, ["alpha"], ("acme", "repo")) is None


def test_github_card_hotspots_skips_the_api_without_candidates(monkeypatch):
    from repowiki.core.hotspots import github_card_hotspots

    graph = _graph_with_edges(["other/b.py"], [])

    def fail(*args, **kwargs):
        raise AssertionError("no request expected without candidates")

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fail)

    fill = github_card_hotspots(graph, ["alpha"], ("acme", "repo"))

    assert fill is not None
    assert fill.queried_files == 0
    assert fill.hotspots == {}


def test_cards_route_loads_bounded_github_hotspots_for_thin_history(monkeypatch, tmp_path):
    project = _project(
        tmp_path,
        {"alpha/core.py": "import beta.runner\nX = 1\n", "beta/runner.py": "Y = 2\n"},
    )
    wiki = _wiki_for(project, {"alpha": ["alpha/core.py"], "beta": ["beta/runner.py"]})
    _seed(monkeypatch, wiki, project)
    monkeypatch.setattr("repowiki.core.github_history.github_origin", lambda root: ("acme", "repo"))
    seen = []

    def fake_counts(owner, repo, paths, **kwargs):
        seen.append((owner, repo, list(paths), kwargs))
        return {"alpha/core.py": 7, "beta/runner.py": 2}

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)
    monkeypatch.setenv("GITHUB_TOKEN", "top-secret")

    with _client(monkeypatch, tmp_path) as client:
        initial_response = client.get("/api/project/p1/cards")
        response = client.get("/api/project/p1/cards", params={"github_history": "true"})

    initial = initial_response.json()
    assert initial["hotspots"] == {
        "source": None,
        "commits": 0,
        "available": False,
        "min_commits": 10,
        "github_history_available": True,
    }
    assert all(card["hotspots"] == [] for card in initial["cards"])
    assert seen == [
        (
            "acme",
            "repo",
            ["alpha/core.py", "beta/runner.py"],
            {"token": "top-secret"},
        )
    ]
    body = response.json()
    assert body["hotspots"]["source"] == "github"
    assert body["hotspots"]["available"] is True
    assert body["hotspots"]["commits"] == 0
    assert body["hotspots"]["queried_files"] == 2
    by_name = {card["name"]: card for card in body["cards"]}
    assert by_name["alpha"]["hotspots"] == [["alpha/core.py", 7]]
    assert by_name["beta"]["hotspots"] == [["beta/runner.py", 2]]
    assert "top-secret" not in json.dumps(body)
    assert "top-secret" not in response.text


def test_cards_route_keeps_thin_history_when_github_request_fails(monkeypatch, tmp_path):
    project = _project(tmp_path, {"alpha/core.py": "X = 1\n"})
    wiki = _wiki_for(project, {"alpha": ["alpha/core.py"]})
    _seed(monkeypatch, wiki, project)
    monkeypatch.setattr("repowiki.core.github_history.github_origin", lambda root: ("acme", "repo"))
    calls = []

    def fake_counts(*args, **kwargs):
        calls.append((args, kwargs))
        return None

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)

    with _client(monkeypatch, tmp_path) as client:
        tried = client.get("/api/project/p1/cards", params={"github_history": "true"}).json()
        plain = client.get("/api/project/p1/cards").json()

    assert len(calls) == 1
    assert tried["hotspots"] == {
        "source": None,
        "commits": 0,
        "available": False,
        "min_commits": 10,
        "github_history_available": True,
    }
    assert tried["cards"][0]["hotspots"] == []
    assert plain["hotspots"]["source"] is None
    assert plain["hotspots"]["github_history_available"] is True
    assert len(calls) == 1


def test_cards_route_without_github_origin_skips_the_api(monkeypatch, tmp_path):
    project = _project(tmp_path, {"alpha/core.py": "X = 1\n"})
    wiki = _wiki_for(project, {"alpha": ["alpha/core.py"]})
    _seed(monkeypatch, wiki, project)
    monkeypatch.setattr("repowiki.core.github_history.github_origin", lambda root: None)

    def fail(*args, **kwargs):
        raise AssertionError("no request expected without a GitHub origin")

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fail)

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/cards", params={"github_history": "true"}).json()

    assert body["hotspots"] == {
        "source": None,
        "commits": 0,
        "available": False,
        "min_commits": 10,
        "github_history_available": False,
    }
    assert body["cards"][0]["hotspots"] == []


def test_cards_route_uses_local_history_without_calling_github(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    _write(repo, "alpha/core.py", "value = 1\n")
    _write(repo, "beta/runner.py", "other = 2\n")
    _commit(repo, "base")
    for index in range(10):
        with (repo / "alpha" / "core.py").open("a", encoding="utf-8") as handle:
            handle.write(f"# touch {index}\n")
        _commit(repo, f"touch {index}")

    project = ProjectContext(name="demo", root=str(repo), files=scan_directory(str(repo)))
    wiki = _wiki_for(project, {"alpha": ["alpha/core.py"], "beta": ["beta/runner.py"]})
    _seed(monkeypatch, wiki, project)

    def fail_origin(root):
        raise AssertionError("origin must not be checked when local history is enough")

    def fail_counts(*args, **kwargs):
        raise AssertionError("GitHub history must not be requested with local history")

    monkeypatch.setattr("repowiki.core.github_history.github_origin", fail_origin)
    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fail_counts)

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/cards", params={"github_history": "true"}).json()

    assert body["hotspots"] == {
        "source": "local",
        "commits": 11,
        "available": True,
        "min_commits": 10,
        "github_history_available": False,
    }
    by_name = {card["name"]: card for card in body["cards"]}
    assert by_name["alpha"]["hotspots"] == [["alpha/core.py", 11]]
    assert by_name["beta"]["hotspots"] == [["beta/runner.py", 1]]
