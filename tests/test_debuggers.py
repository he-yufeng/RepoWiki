"""Static debugger entry-point audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.debuggers import build_debugger_report, serialize_debuggers
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
import pdb
from ipdb import set_trace as trace
import pudb as debugger

def work():
    breakpoint()
    pdb.set_trace()
    trace()
    debugger.post_mortem()
    print("breakpoint()")
    # pdb.set_trace()
    obj.set_trace()
"""

CLEAN_PY = """\
from pdb import set_trace

def ok():
    return 1
"""

BROKEN_PY = "def broken(:\n"

APP_JS = """\
// debugger;
const label = "debugger;";
function run() {
  debugger;
}
/*
debugger;
*/
"""


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    _write(tmp_path, "web/app.js", APP_JS)
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_debugger_report_collects_calls_scripts_and_parse_errors(tmp_path):
    payload = serialize_debuggers(build_debugger_report(_project(_repo(tmp_path))), "demo")

    assert payload["counts"] == {
        "python_files": 3,
        "script_files": 1,
        "files_analyzed": 3,
        "findings": 5,
        "kinds": {"breakpoint": 1, "set_trace": 2, "post_mortem": 1, "debugger": 1},
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/app.py", "line": 6, "column": 5, "kind": "breakpoint"},
        {"path": "pkg/app.py", "line": 7, "column": 5, "kind": "set_trace"},
        {"path": "pkg/app.py", "line": 8, "column": 5, "kind": "set_trace"},
        {"path": "pkg/app.py", "line": 9, "column": 5, "kind": "post_mortem"},
        {"path": "web/app.js", "line": 4, "column": 3, "kind": "debugger"},
    ]
    assert payload["parse_errors"] == [{"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}]
    assert "Python findings cover" in payload["notes"]


def test_debugger_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["debuggers", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 5

    text_result = runner.invoke(cli, ["debuggers", str(repo)])
    assert text_result.exit_code == 0
    assert "Debugger candidates: 5 finding(s) across 3 scanned file(s):" in text_result.stdout
    assert "pkg/app.py:6:5  [breakpoint]" in text_result.stdout
    assert "web/app.js:4:3  [debugger]" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_debugger_cli_check_and_clean_repository(tmp_path):
    runner = CliRunner()
    findings_repo = tmp_path / "findings"
    _write(findings_repo, "app.py", "breakpoint()\n")
    finding = runner.invoke(cli, ["debuggers", str(findings_repo), "--check"])
    assert finding.exit_code == 1
    assert "app.py:1:1  [breakpoint]" in finding.stdout

    clean_repo = tmp_path / "clean"
    _write(clean_repo, "app.py", "def ok():\n    return 1\n")
    clean = runner.invoke(cli, ["debuggers", str(clean_repo)])
    assert clean.exit_code == 0
    assert "No debugger entry points found in 1 scanned file(s)." in clean.stdout
    clean_json = runner.invoke(cli, ["debuggers", str(clean_repo), "--format", "json"])
    empty = json.loads(clean_json.stdout)
    assert empty["counts"]["findings"] == 0
    assert empty["findings"] == []
    assert runner.invoke(cli, ["debuggers", str(clean_repo), "--check"]).exit_code == 0


def test_debugger_cli_check_exits_two_for_partial_coverage_without_findings(tmp_path):
    repo = tmp_path / "partial"
    _write(repo, "broken.py", BROKEN_PY)
    runner = CliRunner()
    result = runner.invoke(cli, ["debuggers", str(repo), "--format", "json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["counts"]["findings"] == 0
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    checked = runner.invoke(cli, ["debuggers", str(repo), "--check"])
    assert checked.exit_code == 2


def test_debugger_cli_requires_existing_directory(tmp_path):
    runner = CliRunner()
    result = runner.invoke(cli, ["debuggers", str(tmp_path / "missing")])
    assert result.exit_code == 2
