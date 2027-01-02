"""Static identity-comparison audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.identity_comparisons import (
    build_identity_comparison_report,
    serialize_identity_comparisons,
)
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
import os

x = value is "ready"
y = value is not 42
z = value is None
w = value is True
v = value is [1, 2]
u = value is f"id-{value}"
t = 1 is value
s = "a" is not "b"
chain = a < b is "x"
tuple_check = value is (1, 2)
dict_check = value is {"a": 1}
negative = value is -1
ok_identity = value is other
ok_bool = value is not False
"""

CLEAN_PY = """\
value is None
value is not True
value is other
value is not False
"""

BROKEN_PY = "def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    _write(tmp_path, "web/app.js", "const ready = value === 'ready';\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_identity_report_collects_literals_and_skips_singletons(tmp_path):
    payload = serialize_identity_comparisons(
        build_identity_comparison_report(_project(_repo(tmp_path))), "demo"
    )

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "findings": 10,
        "kinds": {"string": 4, "bytes": 0, "number": 3, "container": 3, "constant": 0},
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/app.py", "line": 3, "column": 5, "operator": "is", "kind": "string"},
        {"path": "pkg/app.py", "line": 4, "column": 5, "operator": "is not", "kind": "number"},
        {"path": "pkg/app.py", "line": 7, "column": 5, "operator": "is", "kind": "container"},
        {"path": "pkg/app.py", "line": 8, "column": 5, "operator": "is", "kind": "string"},
        {"path": "pkg/app.py", "line": 9, "column": 5, "operator": "is", "kind": "number"},
        {"path": "pkg/app.py", "line": 10, "column": 5, "operator": "is not", "kind": "string"},
        {"path": "pkg/app.py", "line": 11, "column": 9, "operator": "is", "kind": "string"},
        {"path": "pkg/app.py", "line": 12, "column": 15, "operator": "is", "kind": "container"},
        {"path": "pkg/app.py", "line": 13, "column": 14, "operator": "is", "kind": "container"},
        {"path": "pkg/app.py", "line": 14, "column": 12, "operator": "is", "kind": "number"},
    ]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}
    ]
    assert "None or a bool" in payload["notes"]


def test_identity_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["identity-comparisons", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 10

    text_result = runner.invoke(cli, ["identity-comparisons", str(repo)])
    assert text_result.exit_code == 0
    assert (
        "Identity comparison candidates: 10 finding(s) across 2 scanned Python file(s):"
        in text_result.stdout
    )
    assert "pkg/app.py:3:5  [is] string" in text_result.stdout
    assert "pkg/app.py:4:5  [is not] number" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_identity_cli_check_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    findings = runner.invoke(cli, ["identity-comparisons", str(repo), "--check"])
    assert findings.exit_code == 1

    clean_repo = tmp_path / "clean"
    clean_repo.mkdir()
    _write(clean_repo, "app.py", CLEAN_PY)
    clean = runner.invoke(cli, ["identity-comparisons", str(clean_repo), "--check"])
    assert clean.exit_code == 0
    clean_json = runner.invoke(cli, ["identity-comparisons", str(clean_repo), "--format", "json"])
    assert json.loads(clean_json.stdout)["counts"]["findings"] == 0
    clean_text = runner.invoke(cli, ["identity-comparisons", str(clean_repo)])
    assert "No identity comparison candidates found in 1 scanned Python file(s)." in clean_text.stdout

    partial_repo = tmp_path / "partial"
    partial_repo.mkdir()
    _write(partial_repo, "app.py", CLEAN_PY)
    _write(partial_repo, "broken.py", BROKEN_PY)
    partial = runner.invoke(cli, ["identity-comparisons", str(partial_repo), "--check"])
    assert partial.exit_code == 2
    missing = runner.invoke(cli, ["identity-comparisons", str(tmp_path / "missing")])
    assert missing.exit_code == 2
