"""Static dead-module candidates: scanned Python files nobody imports."""

import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.cache import Cache
from repowiki.core.deadmodules import build_dead_module_report, serialize_dead_modules
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "from .used import run\n")
    _write(tmp_path, "pkg/used.py", "def run():\n    return 1\n")
    _write(tmp_path, "pkg/orphan.py", "def orphan():\n    return 2\n")
    _write(tmp_path, "main.py", "from pkg.used import run\n\nrun()\n")
    _write(tmp_path, "tests/test_used.py", "from pkg.used import run\n\ndef test_run():\n    assert run() == 1\n")
    return tmp_path


def test_dead_modules_reports_only_unimported_regular_modules(tmp_path):
    report = build_dead_module_report(_project(_repo(tmp_path)))

    assert report.candidates == ["pkg/orphan.py"]
    assert report.python_files == 5
    assert report.entrypoints_skipped == 1
    assert report.tests_skipped == 1
    assert report.initializers_skipped == 1

    payload = serialize_dead_modules(report, "demo")
    assert payload["root"] == "demo"
    assert payload["candidates"] == ["pkg/orphan.py"]
    assert payload["counts"] == {
        "python_files": 5,
        "candidates": 1,
        "entrypoints_skipped": 1,
        "tests_skipped": 1,
        "initializers_skipped": 1,
    }


def test_dead_modules_test_only_import_still_counts_as_use(tmp_path):
    _write(tmp_path, "pkg/helper.py", "def helper():\n    return 3\n")
    _write(tmp_path, "tests/test_helper.py", "from pkg.helper import helper\n\ndef test_helper():\n    assert helper() == 3\n")
    _write(tmp_path, "pkg/other.py", "def other():\n    return 4\n")

    report = build_dead_module_report(_project(tmp_path))

    assert report.candidates == ["pkg/other.py"]


def test_dead_modules_dunder_main_is_not_a_candidate(tmp_path):
    _write(tmp_path, "tool/__main__.py", "print('run')\n")
    _write(tmp_path, "tool/leftover.py", "VALUE = 1\n")

    report = build_dead_module_report(_project(tmp_path))

    assert report.candidates == ["tool/leftover.py"]
    assert report.entrypoints_skipped == 1


def test_dead_modules_cli_json_text_and_check(tmp_path):
    repo = _repo(tmp_path)

    result = CliRunner().invoke(cli, ["dead-modules", str(repo), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["candidates"] == ["pkg/orphan.py"]
    assert payload["counts"]["candidates"] == 1

    text = CliRunner().invoke(cli, ["dead-modules", str(repo)])
    assert text.exit_code == 0
    assert "pkg/orphan.py" in text.stdout

    checked = CliRunner().invoke(cli, ["dead-modules", str(repo), "--check"])
    assert checked.exit_code == 1


def test_dead_modules_cli_clean_repo_check_passes(tmp_path):
    _write(tmp_path, "main.py", "from helper import run\n\nrun()\n")
    _write(tmp_path, "helper.py", "def run():\n    return 1\n")

    result = CliRunner().invoke(cli, ["dead-modules", str(tmp_path), "--check"])
    assert result.exit_code == 0, result.output
    assert "No unimported modules" in result.stdout


def test_dead_modules_route_returns_candidates_and_404(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from repowiki.server import app as app_module
    from repowiki.server.models import ProjectInfo

    repo = _repo(tmp_path / "repo")

    project = ProjectContext(name="demo", root=str(repo), files=scan_directory(str(repo)))
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))

    with TestClient(app_module.create_app(static_dir=tmp_path / "missing")) as client:
        resp = client.get("/api/project/p1/dead-modules")
        missing = client.get("/api/project/nope/dead-modules")

    assert resp.status_code == 200
    assert resp.json()["candidates"] == ["pkg/orphan.py"]
    assert resp.json()["counts"]["candidates"] == 1
    assert missing.status_code == 404
