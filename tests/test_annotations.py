"""Static Python type-annotation coverage report, CLI and exit codes."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "VALUE = 1\n")
    _write(
        tmp_path,
        "pkg/models.py",
        "from typing import Any\n"
        "class Item:\n"
        "    def __init__(self, value: int, label: str = 'x') -> None:\n"
        "        self.value = value\n"
        "\n"
        "    def _hidden(self, value):\n"
        "        pass\n"
        "\n"
        "    @classmethod\n"
        "    def build(cls, raw: str) -> 'Item':\n"
        "        return cls(raw)\n"
        "\n"
        "    @staticmethod\n"
        "    def helper(value: int, flag) -> None:\n"
        "        pass\n"
        "\n"
        "async def fetch(url: str, *, timeout: int = 1, **kwargs) -> bytes:\n"
        "    return b''\n"
        "\n"
        "def _private(x: int) -> int:\n"
        "    return x\n"
        "\n"
        "def outer(a: int):\n"
        "    def inner(b):\n"
        "        return b\n"
        "    fn = lambda value: value\n"
        "    return inner(a)\n",
    )
    _write(tmp_path, "pkg/broken.py", "def broken(:\n")
    _write(tmp_path, "web/app.js", "function ignored() { return 1; }\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root):
    from repowiki.core.annotations import build_annotation_report, serialize_annotations

    return serialize_annotations(build_annotation_report(_project(root)), "demo")


def test_annotation_report_counts_functions_parameters_returns_and_parse_errors(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "functions": 8,
        "fully_annotated": 3,
        "parameters": 12,
        "annotated_parameters": 8,
        "returns": 8,
        "annotated_returns": 5,
        "total": 20,
        "annotated": 13,
        "missing": 5,
        "coverage": 0.65,
        "parse_errors": 1,
    }
    assert payload["missing"] == [
        {
            "path": "pkg/models.py",
            "kind": "method",
            "name": "Item._hidden",
            "line": 6,
            "missing_parameters": ["value"],
            "missing_return": True,
        },
        {
            "path": "pkg/models.py",
            "kind": "method",
            "name": "Item.helper",
            "line": 14,
            "missing_parameters": ["flag"],
            "missing_return": False,
        },
        {
            "path": "pkg/models.py",
            "kind": "function",
            "name": "fetch",
            "line": 17,
            "missing_parameters": ["kwargs"],
            "missing_return": False,
        },
        {
            "path": "pkg/models.py",
            "kind": "function",
            "name": "outer",
            "line": 23,
            "missing_parameters": [],
            "missing_return": True,
        },
        {
            "path": "pkg/models.py",
            "kind": "function",
            "name": "outer.inner",
            "line": 24,
            "missing_parameters": ["b"],
            "missing_return": True,
        },
    ]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"},
    ]
    assert "self" in payload["notes"].lower() or "receiver" in payload["notes"].lower()
    assert "nested" in payload["notes"].lower()


def test_annotation_report_empty_project_is_full_and_zero_slot_function_counts_return(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert _payload(empty)["counts"]["coverage"] == 1.0
    assert _payload(empty)["counts"]["total"] == 0

    repo = tmp_path / "repo"
    _write(repo, "zero.py", "def zero():\n    return 1\n\ndef typed() -> None:\n    return None\n")
    payload = _payload(repo)
    assert payload["counts"]["functions"] == 2
    assert payload["counts"]["parameters"] == 0
    assert payload["counts"]["returns"] == 2
    assert payload["counts"]["annotated_returns"] == 1
    assert payload["missing"] == [{
        "path": "zero.py",
        "kind": "function",
        "name": "zero",
        "line": 1,
        "missing_parameters": [],
        "missing_return": True,
    }]


def test_annotations_cli_json_and_text(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["annotations", str(repo), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["root"] == str(repo)
    assert payload["counts"]["coverage"] == 0.65
    assert payload["counts"]["missing"] == 5
    assert "pkg/broken.py" in result.stderr
    assert "could not be parsed" in payload["partial_coverage"]

    text = runner.invoke(cli, ["annotations", str(repo)])
    assert text.exit_code == 0, text.output
    assert "Type annotation coverage: 65.0% (13 of 20 annotations) across 2 Python file(s)" in text.stdout
    assert "pkg/models.py:6  [method] Item._hidden  missing: value, return" in text.stdout
    assert "pkg/models.py:14  [method] Item.helper  missing: flag" in text.stdout
    assert "pkg/models.py:24  [function] outer.inner  missing: b, return" in text.stdout
    assert "nested" in text.stdout.lower()


def test_annotations_check_and_min_coverage_exit_codes(tmp_path):
    runner = CliRunner()
    repo = tmp_path / "repo"
    _write(
        repo,
        "app.py",
        "def complete(value: int) -> int:\n"
        "    return value\n"
        "\n"
        "def missing(payload):\n"
        "    return payload\n",
    )
    clean = runner.invoke(cli, ["annotations", str(repo), "--check", "--min-coverage", "50", "--format", "json"])
    assert clean.exit_code == 0, clean.output
    assert json.loads(clean.stdout)["counts"]["coverage"] == 0.5

    strict = runner.invoke(cli, ["annotations", str(repo), "--check", "--min-coverage", "51", "--format", "json"])
    assert strict.exit_code == 1, strict.output
    assert json.loads(strict.stdout)["counts"]["missing"] == 1

    missing_flag = runner.invoke(cli, ["annotations", str(repo), "--min-coverage", "50"])
    assert missing_flag.exit_code == 2
    assert "--min-coverage requires --check" in missing_flag.output

    bad_range = runner.invoke(cli, ["annotations", str(repo), "--check", "--min-coverage", "101"])
    assert bad_range.exit_code == 2
    assert "between 0 and 100" in bad_range.output

    (repo / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    partial = runner.invoke(cli, ["annotations", str(repo), "--check", "--min-coverage", "50", "--format", "json"])
    assert partial.exit_code == 2, partial.output
    assert "could not be parsed" in json.loads(partial.stdout)["partial_coverage"]

    (repo / "app.py").write_text("def typed(value: int) -> int:\n    return value\n", encoding="utf-8")
    clean_but_partial = runner.invoke(cli, ["annotations", str(repo), "--check", "--format", "json"])
    assert clean_but_partial.exit_code == 2, clean_but_partial.output
    assert json.loads(clean_but_partial.stdout)["missing"] == []
