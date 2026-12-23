"""Python function complexity from real scanned source files."""

import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "")
    _write(tmp_path, "pkg/simple.py", "def plain():\n    return 1\n")
    _write(
        tmp_path,
        "pkg/branches.py",
        "def decide(value):\n"
        "    if value > 0:\n"
        "        return 1\n"
        "    elif value < 0:\n"
        "        return -1\n"
        "    return 0\n\n"
        "def scan(items):\n"
        "    matches = []\n"
        "    for item in items:\n"
        "        if item and item.active:\n"
        "            matches.append(item)\n"
        "    return [x for x in items if x if x.active]\n",
    )
    _write(
        tmp_path,
        "pkg/workflow.py",
        "class Workflow:\n"
        "    def run(self, node):\n"
        "        match node:\n"
        "            case 'a' | 'b':\n"
        "                return 1\n"
        "            case _:\n"
        "                return 0\n\n"
        "async def fallback(value):\n"
        "    try:\n"
        "        result = await value()\n"
        "    except ValueError:\n"
        "        result = 0\n"
        "    except TypeError:\n"
        "        result = 1\n"
        "    return result if result else -1\n",
    )
    _write(
        tmp_path,
        "pkg/nested.py",
        "def outer(x):\n"
        "    def inner(y):\n"
        "        if y:\n"
        "            return 1\n"
        "        return 0\n"
        "    return inner(x)\n",
    )
    _write(tmp_path, "pkg/broken.py", "def broken(:\n")
    _write(tmp_path, "pkg/browser.js", "if (window) { console.log('ignored'); }\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root):
    from repowiki.core.complexity import build_complexity_report, serialize_complexity

    return serialize_complexity(build_complexity_report(_project(root)), "demo")


def test_complexity_counts_each_function_without_double_counting_nested_scopes(tmp_path):
    payload = _payload(_repo(tmp_path))
    entries = {entry["qualified_name"]: entry for entry in payload["functions"]}

    assert entries["plain"]["complexity"] == 1
    assert entries["decide"]["complexity"] == 3
    assert entries["scan"]["complexity"] == 6
    assert entries["Workflow.run"]["complexity"] == 2
    assert entries["fallback"]["complexity"] == 4
    assert entries["outer"]["complexity"] == 1
    assert entries["outer.<locals>.inner"]["complexity"] == 2
    assert entries["Workflow.run"]["kind"] == "method"
    assert entries["fallback"]["is_async"] is True
    assert entries["scan"]["path"] == "pkg/branches.py"
    assert entries["scan"]["line"] == 8
    assert entries["scan"]["end_line"] == 13


def test_guarded_wildcard_match_case_counts_as_a_decision(tmp_path):
    _write(
        tmp_path,
        "guarded.py",
        "def guarded(value):\n"
        "    match value:\n"
        "        case _ if value is not None:\n"
        "            return 1\n"
        "        case _:\n"
        "            return 0\n",
    )

    payload = _payload(tmp_path)

    assert payload["functions"][0]["complexity"] == 2


def test_complexity_sorting_counts_and_parse_errors(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["root"] == "demo"
    assert payload["counts"] == {
        "python_files": 5,
        "functions": 7,
        "max_complexity": 6,
        "parse_errors": 1,
    }
    assert [entry["complexity"] for entry in payload["functions"]] == [6, 4, 3, 2, 2, 1, 1]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"},
    ]
    assert "not a maintainability score" in payload["notes"]


def test_complexity_cli_json_limit_minimum_and_text(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(
        cli,
        ["complexity", str(repo), "--min-complexity", "3", "--limit", "1", "--format", "json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["counts"]["functions"] == 7
    assert payload["counts"]["reported"] == 1
    assert payload["counts"]["matched"] == 3
    assert payload["counts"]["max_complexity"] == 6
    assert len(payload["functions"]) == 1
    assert payload["functions"][0]["qualified_name"] == "scan"
    assert payload["truncated"] is True

    text = runner.invoke(cli, ["complexity", str(repo), "--min-complexity", "6"])
    assert text.exit_code == 0, text.output
    assert "pkg/branches.py:8 scan" in text.stdout
    assert "complexity=6" in text.stdout
    assert "decide" not in text.stdout
    assert "Parse errors: 1 file(s) skipped." in text.stderr


def test_complexity_cli_rejects_invalid_bounds(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    for args in (["--limit", "0"], ["--min-complexity", "0"]):
        result = runner.invoke(cli, ["complexity", str(repo), *args])
        assert result.exit_code == 2


def test_complexity_route_returns_report_and_404(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from repowiki.core.cache import Cache
    from repowiki.core.models import ScanReport
    from repowiki.server import app as app_module
    from repowiki.server.models import ProjectInfo

    repo = _repo(tmp_path / "repo")
    project = _project(repo)
    project.coverage = ScanReport(candidates=2, kept=1)
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))

    with TestClient(app_module.create_app(static_dir=tmp_path / "missing")) as client:
        resp = client.get("/api/project/p1/complexity")
        missing = client.get("/api/project/nope/complexity")

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["root"] == "demo"
    assert payload["counts"]["max_complexity"] == 6
    assert payload["functions"][0]["qualified_name"] == "scan"
    assert payload["partial_coverage"].startswith("1 of 2 files")
    assert missing.status_code == 404
