"""Static Python TODO/FIXME comment audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.todos import build_todo_report, serialize_todos


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


MARKERS = """\
# TODO: clean up this branch
value = "TODO: inside a string"
# FIXME(owner): retry later
# This mentions TODO in prose and then FIXME: second marker is ignored
# todo: lowercase does not count
# This is a normal comment
"""


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "VALUE = 1\n")
    _write(tmp_path, "pkg/markers.py", MARKERS)
    _write(tmp_path, "pkg/clean.py", "# clean\n\ndef ok():\n    return 'HACK'\n")
    _write(tmp_path, "pkg/broken.py", "value = (1\n")
    _write(tmp_path, "web/app.js", "// TODO: other languages are not scanned\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root):
    return serialize_todos(build_todo_report(_project(root)), "demo")


def test_todo_report_collects_python_comment_markers_and_parse_errors(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"] == {
        "python_files": 4,
        "files_analyzed": 3,
        "markers": 3,
        "tags": {"TODO": 2, "FIXME": 1, "HACK": 0, "XXX": 0, "BUG": 0},
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/markers.py", "line": 1, "column": 1, "tag": "TODO", "text": "clean up this branch"},
        {"path": "pkg/markers.py", "line": 3, "column": 1, "tag": "FIXME", "text": "(owner): retry later"},
        {"path": "pkg/markers.py", "line": 4, "column": 1, "tag": "TODO", "text": "in prose and then FIXME: second marker is ignored"},
    ]
    assert payload["parse_errors"][0]["path"] == "pkg/broken.py"
    assert "Strings, docstrings" in payload["notes"]


def test_todo_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["todos", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Parse skipped" not in json_result.stdout
    assert "Parse skipped pkg/broken.py" in json_result.stderr
    expected = _payload(repo)
    expected["root"] = str(repo)
    expected["partial_coverage"] = "1 Python file(s) could not be parsed"
    assert json.loads(json_result.stdout) == expected

    text_result = runner.invoke(cli, ["todos", str(repo)])
    assert text_result.exit_code == 0
    assert "TODO markers: 3 marker(s) across 3 Python file(s)" in text_result.stdout
    assert "pkg/markers.py:1:1" in text_result.stdout
    assert "[FIXME]" in text_result.stdout
    assert "in prose and then FIXME" in text_result.stdout
    assert "other languages are not scanned" not in text_result.stdout
    assert "Parse skipped pkg/broken.py" in text_result.stderr


def test_todo_cli_reports_partial_coverage_and_clean_repository(tmp_path):
    clean = tmp_path / "clean"
    _write(clean, "app.py", "def ok():\n    return 1\n")
    runner = CliRunner()
    clean_result = runner.invoke(cli, ["todos", str(clean)])
    assert clean_result.exit_code == 0
    assert "No TODO, FIXME, HACK, XXX or BUG markers found in 1 Python file(s)." in clean_result.stdout
    empty_payload = json.loads(runner.invoke(cli, ["todos", str(clean), "--format", "json"]).stdout)
    assert empty_payload["counts"]["markers"] == 0
    assert empty_payload["findings"] == []


def test_todo_cli_requires_existing_directory(tmp_path):
    runner = CliRunner()
    result = runner.invoke(cli, ["todos", str(tmp_path / "missing")])
    assert result.exit_code == 2
