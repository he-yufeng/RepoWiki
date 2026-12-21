import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli


def _dead_code(repo, *args):
    return CliRunner().invoke(cli, ["dead-code", str(repo), *args])


def _repo(tmp_path, source, extra=None):
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    for name, text in (extra or {}).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_dead_code_reports_json_and_text(tmp_path):
    repo = _repo(
        tmp_path,
        "def used():\n    return 1\n\n"
        "def orphan():\n    return 2\n\n"
        "class Leftover:\n    pass\n\n"
        "used()\n",
    )

    result = _dead_code(repo, "--format", "json")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "root": str(repo),
        "unreferenced": [
            {"path": "app.py", "name": "orphan", "kind": "function", "line": 4, "end_line": 5},
            {"path": "app.py", "name": "Leftover", "kind": "class", "line": 7, "end_line": 8},
        ],
        "counts": {
            "python_files": 1,
            "definitions": 3,
            "unreferenced": 2,
            "parse_errors": 0,
        },
        "parse_errors": [],
    }

    text = _dead_code(repo)
    assert text.exit_code == 0 and not text.stderr
    assert "2 unreferenced top-level definition(s) across 3 definition(s) in 1 Python file(s):" in text.stdout
    assert "  app.py:4  function orphan" in text.stdout
    assert "  app.py:7  class Leftover" in text.stdout
    assert "Static Python name references only" in text.stdout


def test_dead_code_clean_repo_text_and_json(tmp_path):
    repo = _repo(tmp_path, "def main():\n    return 1\n\nmain()\n")
    result = _dead_code(repo, "--format", "json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["unreferenced"] == []
    assert payload["counts"] == {
        "python_files": 1,
        "definitions": 1,
        "unreferenced": 0,
        "parse_errors": 0,
    }

    text = _dead_code(repo)
    assert text.exit_code == 0
    assert "No unreferenced top-level definitions in 1 definition(s) across 1 Python file(s)." in text.stdout


@pytest.mark.parametrize("has_unused,partial,parse_error,exit_code", [
    (False, False, False, 0),
    (False, True, False, 2),
    (False, False, True, 2),
    (True, False, False, 1),
    (True, True, False, 1),
    (True, False, True, 1),
])
def test_dead_code_check_exit_codes(tmp_path, has_unused, partial, parse_error, exit_code):
    source = "def orphan():\n    pass\n" if has_unused else "def alive():\n    return 1\n\nalive()\n"
    extra = {}
    if partial:
        extra["binary.py"] = ""
    repo = _repo(tmp_path, source, extra)
    if partial:
        (repo / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    if parse_error:
        (repo / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    result = _dead_code(repo, "--check", "--format", "json")
    assert result.exit_code == exit_code, result.output
    payload = json.loads(result.stdout)
    assert bool(payload["unreferenced"]) == has_unused
    if partial:
        assert "Partial coverage:" in result.stderr
        assert "binary" in payload["partial_coverage"]
    if parse_error:
        assert "broken.py" in result.stderr
        assert payload["parse_errors"]
        assert "could not be parsed" in payload["partial_coverage"]
    if not partial and not parse_error:
        assert result.stderr == "" and "partial_coverage" not in payload

    if (partial or parse_error) and not has_unused:
        inspection = _dead_code(repo)
        assert inspection.exit_code == 0
        assert "No unreferenced top-level definitions" in inspection.stdout
