"""Route-level tests for the insights router (repo map, hotspots, diff review)."""

from __future__ import annotations

import subprocess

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
    # keep the lifespan cache out of the real home directory
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))
    return TestClient(app_module.create_app(static_dir=tmp_path / "missing"))


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _make_git_repo(repo):
    subprocess.run(
        ["git", "init", "-b", "main", str(repo)], check=True, capture_output=True
    )
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    (repo / "core").mkdir()
    (repo / "core" / "engine.py").write_text(
        "from .store import save\n\ndef run(): ...\n"
    )
    (repo / "core" / "store.py").write_text("from .cache import warm\n\ndef save(): ...\n")
    (repo / "core" / "cache.py").write_text("def warm(): ...\n")
    (repo / "notes.py").write_text("# orphan\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")


def _seed_project(monkeypatch, root, project_id="p1"):
    files = scan_directory(str(root))
    project = ProjectContext(name="demo", root=str(root), files=files)
    monkeypatch.setitem(app_module._projects, project_id, {
        "info": ProjectInfo(id=project_id, name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })


# --- repo map ---

def test_map_ranks_imported_utilities_first(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/map").json()

    assert body["file_count"] == 4
    # store.py imports cache.py directly, engine.py transitively
    top = body["entries"][0]
    assert top["rank"] == 1
    assert top["path"] == "core/cache.py"
    assert top["language"] == "python"
    assert top["lines"] >= 1
    assert top["score"] > 0
    assert {e["path"] for e in body["entries"]} == {
        "core/cache.py", "core/store.py", "core/engine.py", "notes.py",
    }


def test_map_top_parameter_caps_and_validates(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        assert len(client.get("/api/project/p1/map?top=2").json()["entries"]) == 2
        bad = client.get("/api/project/p1/map?top=0")
        assert bad.status_code == 400
        assert client.get("/api/project/nope/map").status_code == 404


# --- diff review ---

def test_diff_returns_changed_files_in_review_order(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    (repo / "core" / "cache.py").write_text("def warm(): ...\n# changed\n")
    (repo / "core" / "new_mod.py").write_text("def fresh(): ...\n")
    _git(repo, "add", "core/new_mod.py")
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.post("/api/project/p1/diff", json={"refspec": "HEAD"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["refspec"] == "HEAD"
    assert body["changed"] == 2
    cache = body["entries"][0]
    assert cache["path"] == "core/cache.py"
    assert cache["change"] == "M"
    assert cache["rank"] == 1
    assert cache["direct_dependents"] == 1
    assert cache["transitive_dependents"] == 2
    fresh = body["entries"][1]
    assert fresh["path"] == "core/new_mod.py"
    assert fresh["change"] == "A"


def test_diff_unknown_project_and_bad_refspec(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        assert client.post("/api/project/nope/diff", json={}).status_code == 404
        bad = client.post("/api/project/p1/diff", json={"refspec": "HEAD~99"})
        assert bad.status_code == 400
        assert "cannot diff" in bad.json()["error"]
        empty = client.post("/api/project/p1/diff", json={"refspec": "  "})
        assert empty.status_code == 400


def test_diff_on_shallow_clone_adds_hint(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    shallow = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "--depth", "1", f"file://{repo}", str(shallow)],
        check=True, capture_output=True,
    )
    _seed_project(monkeypatch, shallow)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.post("/api/project/p1/diff", json={"refspec": "HEAD~1"})

    assert resp.status_code == 400
    assert "shallow" in resp.json()["error"]


# --- hotspots ---

def _add_commits(repo, rounds=11):
    for i in range(rounds):
        with (repo / "core" / "store.py").open("a") as fh:
            fh.write(f"# touch {i}\n")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-m", f"touch {i}")


def test_hotspots_rank_by_churn_and_importers(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _add_commits(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        body = client.get("/api/project/p1/hotspots").json()

    assert body["root"] == "demo"
    assert body["available"] is True and body["source"] == "local"
    assert body["commits"] == 12 and body["min_commits"] == 10
    assert body["entries"][0] == {
        "path": "core/store.py", "touches": 12, "importers": 1, "score": 24,
    }
    assert "since" not in body and "queried_files" not in body


def test_hotspots_since_and_parameter_validation(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _add_commits(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        windowed = client.get("/api/project/p1/hotspots", params={"since": "2099-01-01"}).json()
        capped = client.get("/api/project/p1/hotspots", params={"limit": 1}).json()
        bad_since = client.get("/api/project/p1/hotspots", params={"since": "0d"})
        bad_limit = client.get("/api/project/p1/hotspots", params={"limit": 0})
        too_many = client.get("/api/project/p1/hotspots", params={"limit": 101})
        missing = client.get("/api/project/nope/hotspots")

    assert windowed["available"] is False and windowed["commits"] == 0
    assert windowed["since"] == "2099-01-01T00:00:00Z" and windowed["entries"] == []
    assert len(capped["entries"]) == 1
    assert bad_since.status_code == 400 and "invalid since" in bad_since.json()["error"]
    assert bad_limit.status_code == 400 and "limit" in bad_limit.json()["error"]
    assert too_many.status_code == 400
    assert missing.status_code == 404


def test_hotspots_github_history_fallback_for_thin_clone(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _seed_project(monkeypatch, repo)
    monkeypatch.setattr("repowiki.core.github_history.github_origin", lambda root: ("acme", "repo"))
    monkeypatch.setattr(
        "repowiki.core.hotspots.file_commit_counts",
        lambda owner, name, paths, **kwargs: {"core/store.py": 20, "core/cache.py": 5},
    )

    with _client(monkeypatch, tmp_path) as client:
        thin = client.get("/api/project/p1/hotspots").json()
        fallback = client.get(
            "/api/project/p1/hotspots", params={"github_history": "true"}
        ).json()

    assert thin["available"] is False and thin["entries"] == []
    assert fallback["available"] is True and fallback["source"] == "github"
    assert fallback["queried_files"] == 4
    assert fallback["entries"][0] == {
        "path": "core/store.py", "touches": 20, "importers": 1, "score": 40,
    }


def test_hotspots_github_flag_does_not_call_api_when_local_history_is_enough(
    monkeypatch, tmp_path
):
    repo = tmp_path / "repo"
    _make_git_repo(repo)
    _add_commits(repo)
    _seed_project(monkeypatch, repo)
    monkeypatch.setattr("repowiki.core.github_history.github_origin", lambda root: ("acme", "repo"))

    def fail(*args, **kwargs):
        raise AssertionError("GitHub history must not be requested with local history")

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fail)

    with _client(monkeypatch, tmp_path) as client:
        body = client.get(
            "/api/project/p1/hotspots", params={"github_history": "true"}
        ).json()

    assert body["available"] is True and body["source"] == "local"


# --- affected tests ---

def _write_affected_repo(repo):
    files = {
        "src/pkg/__init__.py": "",
        "src/pkg/leaf.py": "value = 1\n",
        "src/pkg/mid.py": "from .leaf import value\n",
        "src/pkg/test_direct.py": "from .leaf import value\n",
        "src/pkg/test_mid.py": "from .mid import value\n",
        "web/src/store.ts": "export const store = {};\n",
        "web/src/store.test.ts": "import { store } from './store';\n",
    }
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_affected_tests_files_mode_normalizes_explains_and_reports_unindexed(
    monkeypatch, tmp_path
):
    repo = tmp_path / "repo"
    _write_affected_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.post(
            "/api/project/p1/affected-tests",
            json={
                "files": [r".\src\pkg\leaf.py", "src/pkg/leaf.py", "src/pkg/missing.py"],
                "explain": True,
            },
        )

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "changed": [{
            "path": "src/pkg/leaf.py",
            "change": "M",
            "tests": [
                {
                    "path": "src/pkg/test_direct.py",
                    "hops": 1,
                    "witness": ["src/pkg/test_direct.py", "src/pkg/leaf.py"],
                },
                {
                    "path": "src/pkg/test_mid.py",
                    "hops": 2,
                    "witness": ["src/pkg/test_mid.py", "src/pkg/mid.py", "src/pkg/leaf.py"],
                },
            ],
        }],
        "tests": ["src/pkg/test_direct.py", "src/pkg/test_mid.py"],
        "unindexed": ["src/pkg/missing.py"],
    }


def test_affected_tests_refspec_mode_uses_git_diff_and_depth(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _write_affected_repo(repo)
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    _git(repo, "config", "user.email", "t@t.t")
    _git(repo, "config", "user.name", "t")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")
    (repo / "src" / "pkg" / "leaf.py").write_text("value = 2\n", encoding="utf-8")
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.post(
            "/api/project/p1/affected-tests",
            json={"refspec": "HEAD", "depth": 1, "explain": False},
        )

    assert resp.status_code == 200
    assert resp.json()["changed"] == [{
        "path": "src/pkg/leaf.py",
        "change": "M",
        "tests": [{"path": "src/pkg/test_direct.py", "hops": 1}],
    }]


def test_affected_tests_validates_inputs_and_project(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write_affected_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        assert client.post("/api/project/nope/affected-tests", json={"files": ["src/pkg/leaf.py"]}).status_code == 404
        assert client.post("/api/project/p1/affected-tests", json={}).status_code == 400
        both = client.post(
            "/api/project/p1/affected-tests",
            json={"files": ["src/pkg/leaf.py"], "refspec": "HEAD"},
        )
        assert both.status_code == 400
        depth = client.post(
            "/api/project/p1/affected-tests",
            json={"files": ["src/pkg/leaf.py"], "depth": 0},
        )
        assert depth.status_code == 400
        bad_ref = client.post(
            "/api/project/p1/affected-tests", json={"refspec": "HEAD~99"}
        )
        assert bad_ref.status_code == 400
        assert "cannot diff" in bad_ref.json()["error"]


# --- dataflow ---

def _write_dataflow_repo(repo):
    repo.mkdir()
    (repo / "models.py").write_text(
        "class Config:\n    pass\n\nclass Token:\n    pass\n\nclass Orphan:\n    pass\n",
        encoding="utf-8",
    )
    (repo / "app.py").write_text(
        "from models import Config, Token\n\n"
        "def load() -> Config:\n"
        "    return Config()\n\n"
        "def run(cfg: Config) -> Token:\n"
        "    return Token()\n",
        encoding="utf-8",
    )


def test_dataflow_returns_class_producers_and_consumers(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write_dataflow_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/dataflow")
        missing = client.get("/api/project/nope/dataflow")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "classes": [
            {
                "class": "models.py:Config",
                "producers": ["app.py:load"],
                "consumers": ["app.py:run"],
            },
            {
                "class": "models.py:Token",
                "producers": ["app.py:run"],
                "consumers": [],
            },
        ],
    }
    assert missing.status_code == 404


def test_dataflow_is_not_truncated_by_the_mermaid_budget(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    lines = [f"class C{index:03d}:\n    pass\n\n" for index in range(130)]
    for index in range(130):
        lines.append(
            f"def make_{index:03d}() -> C{index:03d}:\n"
            f"    return C{index:03d}()\n\n"
            f"def use_{index:03d}(value: C{index:03d}) -> None:\n"
            "    pass\n\n"
        )
    (repo / "flow.py").write_text("".join(lines), encoding="utf-8")
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/dataflow")

    assert resp.status_code == 200
    classes = resp.json()["classes"]
    assert len(classes) == 130
    assert classes[-1] == {
        "class": "flow.py:C129",
        "producers": ["flow.py:make_129"],
        "consumers": ["flow.py:use_129"],
    }


# --- import cycles ---

def _write_cycles_repo(repo):
    repo.mkdir()
    files = {
        "src/a.py": "from .b import value\n",
        "src/b.py": "from .a import value\n",
        "src/c.py": "from .d import value\n",
        "src/d.py": "from .c import value\n",
        "src/entry.py": "from .a import value\n",
    }
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def test_cycles_returns_groups_and_real_closed_paths(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    _write_cycles_repo(repo)
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/cycles")
        missing = client.get("/api/project/nope/cycles")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "cycles": [
            {
                "files": ["src/a.py", "src/b.py"],
                "witness": ["src/a.py", "src/b.py", "src/a.py"],
            },
            {
                "files": ["src/c.py", "src/d.py"],
                "witness": ["src/c.py", "src/d.py", "src/c.py"],
            },
        ],
    }
    assert missing.status_code == 404


def test_cycles_returns_every_group(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for index in range(11):
        (repo / f"p{index}.py").write_text(f"from .q{index} import value\n", encoding="utf-8")
        (repo / f"q{index}.py").write_text(f"from .p{index} import value\n", encoding="utf-8")
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/cycles")

    assert resp.status_code == 200
    assert len(resp.json()["cycles"]) == 11


# --- test map ---

def test_testmap_route_returns_sources_gaps_and_counts(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text("def answer():\n    return 42\n", encoding="utf-8")
    (repo / "orphan.py").write_text("value = 1\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_core.py").write_text(
        "from core import answer\n", encoding="utf-8"
    )
    (repo / "tests" / "test_empty.py").write_text(
        "def test_nothing():\n    assert True\n", encoding="utf-8"
    )
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/testmap")
        missing = client.get("/api/project/nope/testmap")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "sources": [
            {
                "path": "core.py",
                "tests": [{"path": "tests/test_core.py", "symbols": ["answer"]}],
            },
        ],
        "untested_sources": ["orphan.py"],
        "unreferencing_tests": ["tests/test_empty.py"],
        "counts": {
            "test_files": 2,
            "reached_sources": 1,
            "untested_sources": 1,
            "unreferencing_tests": 1,
        },
    }
    assert missing.status_code == 404


# --- unused imports ---

def test_unused_imports_route_returns_candidates_and_counts(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text(
        "import os\nfrom pathlib import Path\nprint(os.name)\n", encoding="utf-8"
    )
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/unused-imports")
        missing = client.get("/api/project/nope/unused-imports")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "unused": [
            {
                "path": "core.py", "name": "Path", "source": "from pathlib import Path",
                "kind": "from", "line": 2,
            },
        ],
        "counts": {
            "python_files": 1, "imports": 2, "unused": 1,
            "skipped_files": 0, "parse_errors": 0,
        },
        "parse_errors": [],
    }
    assert missing.status_code == 404


# --- exports ---

def test_exports_route_returns_violations_and_counts(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text(
        "value = 1\n__all__ = [\"value\", \"gone\"]\n", encoding="utf-8"
    )
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/exports")
        missing = client.get("/api/project/nope/exports")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "violations": [{"path": "core.py", "name": "gone", "line": 2}],
        "counts": {
            "python_files": 1, "modules_checked": 1, "violations": 1,
            "dynamic_all_skipped": 0, "parse_errors": 0,
        },
        "parse_errors": [],
        "notes": (
            "Static __all__ checks only; literal lists are inspected, dynamic __all__ "
            "expressions are skipped, and names bound at module scope including imports "
            "count as defined. Runtime star imports and dynamic getattr are not followed."
        ),
    }
    assert missing.status_code == 404


# --- dead code ---

def test_dead_code_route_returns_unreferenced_definitions_and_counts(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "core.py").write_text(
        "def used():\n    return 1\n\n"
        "def orphan():\n    return 2\n\n"
        "used()\n",
        encoding="utf-8",
    )
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/dead-code")
        missing = client.get("/api/project/nope/dead-code")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "unreferenced": [
            {"path": "core.py", "name": "orphan", "kind": "function", "line": 4, "end_line": 5},
        ],
        "counts": {
            "python_files": 1,
            "definitions": 2,
            "unreferenced": 1,
            "parse_errors": 0,
        },
        "parse_errors": [],
    }
    assert missing.status_code == 404


# --- coupling ---

def test_coupling_route_reports_module_coupling(monkeypatch, tmp_path):
    repo = tmp_path / "repo"
    (repo / "api").mkdir(parents=True)
    (repo / "core").mkdir()
    (repo / "api" / "handler.py").write_text("from core.engine import run\n", encoding="utf-8")
    (repo / "core" / "engine.py").write_text("def run(): ...\n", encoding="utf-8")
    _seed_project(monkeypatch, repo)

    with _client(monkeypatch, tmp_path) as client:
        resp = client.get("/api/project/p1/coupling")
        missing = client.get("/api/project/nope/coupling")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "counts": {"modules": 2, "files": 2, "inter_module_edges": 1},
        "modules": [
            {
                "module": "api", "files": 1, "afferent": 0, "efferent": 1, "instability": 1.0,
                "imports": ["core"], "imported_by": [],
            },
            {
                "module": "core", "files": 1, "afferent": 1, "efferent": 0, "instability": 0.0,
                "imports": [], "imported_by": ["api"],
            },
        ],
    }
    assert missing.status_code == 404
