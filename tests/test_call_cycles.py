"""Static call-cycle report, CLI output and partial coverage."""

from __future__ import annotations

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.call_cycles import (
    build_call_cycle_report,
    serialize_call_cycles,
)
from repowiki.core.callgraph import build_call_edges
from repowiki.core.models import FileInfo, ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


CYCLE_PY = """\
def first():
    second()

def second():
    first()

def recursive():
    recursive()

def caller():
    first()
"""

OTHER_PY = """\
def lonely():
    pass
"""

BROKEN_PY = "def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "app.py", CYCLE_PY)
    _write(tmp_path, "other.py", OTHER_PY)
    _write(tmp_path, "broken.py", BROKEN_PY)
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_call_graph_keeps_direct_recursion_only_when_requested():
    project = ProjectContext(
        name="demo",
        root="/demo",
        files=[
            FileInfo(
                path="app.py",
                size=len(CYCLE_PY),
                language="python",
                content=CYCLE_PY,
            )
        ],
    )

    default_edges = build_call_edges(project)
    assert default_edges == {
        "app.py:first": {"app.py:second"},
        "app.py:second": {"app.py:first"},
        "app.py:caller": {"app.py:first"},
    }
    with_self = build_call_edges(project, include_self=True)
    assert with_self["app.py:recursive"] == {"app.py:recursive"}
    assert with_self["app.py:first"] == {"app.py:second"}


def test_call_cycle_report_finds_mutual_and_direct_recursion(tmp_path):
    report = build_call_cycle_report(_project(_repo(tmp_path)))

    assert report.python_files == 3
    assert report.files_analyzed == 2
    assert report.functions == 5
    assert report.cycles == [
        (
            ["app.py:first", "app.py:second"],
            ["app.py:first", "app.py:second", "app.py:first"],
        ),
        (
            ["app.py:recursive"],
            ["app.py:recursive", "app.py:recursive"],
        ),
    ]
    assert report.parse_errors == [
        {"path": "broken.py", "line": 1, "error": "invalid Python syntax"}
    ]


def test_serialize_call_cycles_shares_cli_and_api_shape(tmp_path):
    payload = serialize_call_cycles(build_call_cycle_report(_project(_repo(tmp_path))), "demo")

    assert payload["root"] == "demo"
    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "functions": 5,
        "cycles": 2,
        "parse_errors": 1,
    }
    assert payload["cycles"] == [
        {
            "functions": ["app.py:first", "app.py:second"],
            "witness": ["app.py:first", "app.py:second", "app.py:first"],
        },
        {
            "functions": ["app.py:recursive"],
            "witness": ["app.py:recursive", "app.py:recursive"],
        },
    ]
    assert "dynamic dispatch" in payload["notes"]


def test_call_cycles_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["call-cycles", str(repo), "--format", "json"])

    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["cycles"] == 2

    text_result = runner.invoke(cli, ["call-cycles", str(repo)])
    assert text_result.exit_code == 0
    assert "Static call cycles: 2 cycle(s) across 2 scanned Python file(s):" in text_result.stdout
    assert "app.py:first, app.py:second" in text_result.stdout
    assert "app.py:first -> app.py:second -> app.py:first" in text_result.stdout
    assert "app.py:recursive -> app.py:recursive" in text_result.stdout
    assert "Python parse skipped broken.py" in text_result.stderr


def test_call_cycles_cli_check_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    cycles = runner.invoke(cli, ["call-cycles", str(repo), "--check"])
    assert cycles.exit_code == 1

    clean_repo = tmp_path / "clean"
    clean_repo.mkdir()
    _write(clean_repo, "app.py", OTHER_PY)
    clean = runner.invoke(cli, ["call-cycles", str(clean_repo), "--check"])
    assert clean.exit_code == 0
    clean_json = runner.invoke(cli, ["call-cycles", str(clean_repo), "--format", "json"])
    assert json.loads(clean_json.stdout)["counts"]["cycles"] == 0
    assert json.loads(clean_json.stdout)["cycles"] == []

    partial_repo = tmp_path / "partial"
    partial_repo.mkdir()
    _write(partial_repo, "app.py", OTHER_PY)
    _write(partial_repo, "broken.py", BROKEN_PY)
    partial = runner.invoke(cli, ["call-cycles", str(partial_repo), "--check"])
    assert partial.exit_code == 2
    missing = runner.invoke(cli, ["call-cycles", str(tmp_path / "missing")])
    assert missing.exit_code == 2
