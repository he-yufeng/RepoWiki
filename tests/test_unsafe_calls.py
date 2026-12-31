"""Static unsafe-call audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.unsafe_calls import build_unsafe_call_report, serialize_unsafe_calls


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
import builtins
import marshal as m
import os
import os.path
import pickle
import subprocess
import subprocess as sp
from builtins import exec as run_exec
from os import system as shell_out
from pickle import loads
from subprocess import check_output as out

eval("1")
builtins.eval("2")
exec("x = 1")
run_exec("x = 2")
os.system("ls")
shell_out("id")
os.popen("pwd")
sp.run(["ls"], shell=True)
subprocess.check_call(["ls"], shell=1)
out("ls", shell="yes")
subprocess.run(["ls"], shell=False)
subprocess.Popen(["ls"])
loads(b"")
m.loads(b"")
pickle.load(None)
m.load(None)

# eval("commented")
TEXT = "os.system('string')"
obj.system("not os")
subprocess.run(["ls"], shell=None)


def dynamic(flag):
    subprocess.run(["ls"], shell=flag)
"""

CLEAN_PY = """\
import os
import subprocess

value = "eval('text')"
subprocess.run(["ls"], check=True)
obj.run(["ls"], shell=True)
"""

BROKEN_PY = "def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    _write(tmp_path, "web/app.js", "eval('ignored');\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_unsafe_call_report_collects_direct_shell_and_deserialization_calls(tmp_path):
    payload = serialize_unsafe_calls(build_unsafe_call_report(_project(_repo(tmp_path))), "demo")

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "findings": 14,
        "kinds": {"eval": 2, "exec": 2, "shell": 6, "deserialization": 4},
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/app.py", "line": 13, "column": 1, "kind": "eval", "function": "builtins.eval"},
        {"path": "pkg/app.py", "line": 14, "column": 1, "kind": "eval", "function": "builtins.eval"},
        {"path": "pkg/app.py", "line": 15, "column": 1, "kind": "exec", "function": "builtins.exec"},
        {"path": "pkg/app.py", "line": 16, "column": 1, "kind": "exec", "function": "builtins.exec"},
        {"path": "pkg/app.py", "line": 17, "column": 1, "kind": "shell", "function": "os.system"},
        {"path": "pkg/app.py", "line": 18, "column": 1, "kind": "shell", "function": "os.system"},
        {"path": "pkg/app.py", "line": 19, "column": 1, "kind": "shell", "function": "os.popen"},
        {"path": "pkg/app.py", "line": 20, "column": 1, "kind": "shell", "function": "subprocess.run"},
        {"path": "pkg/app.py", "line": 21, "column": 1, "kind": "shell", "function": "subprocess.check_call"},
        {"path": "pkg/app.py", "line": 22, "column": 1, "kind": "shell", "function": "subprocess.check_output"},
        {"path": "pkg/app.py", "line": 25, "column": 1, "kind": "deserialization", "function": "pickle.loads"},
        {"path": "pkg/app.py", "line": 26, "column": 1, "kind": "deserialization", "function": "marshal.loads"},
        {"path": "pkg/app.py", "line": 27, "column": 1, "kind": "deserialization", "function": "pickle.load"},
        {"path": "pkg/app.py", "line": 28, "column": 1, "kind": "deserialization", "function": "marshal.load"},
    ]
    assert payload["parse_errors"] == [{"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}]
    assert "Common import aliases are resolved" in payload["notes"]


def test_unsafe_call_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["unsafe-calls", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 14

    text_result = runner.invoke(cli, ["unsafe-calls", str(repo)])
    assert text_result.exit_code == 0
    assert "Unsafe call candidates: 14 finding(s) across 2 scanned Python file(s):" in text_result.stdout
    assert "pkg/app.py:13:1  [eval] builtins.eval" in text_result.stdout
    assert "pkg/app.py:20:1  [shell] subprocess.run" in text_result.stdout
    assert "pkg/app.py:25:1  [deserialization] pickle.loads" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_unsafe_call_cli_check_and_clean_repository(tmp_path):
    runner = CliRunner()
    findings_repo = tmp_path / "findings"
    _write(findings_repo, "app.py", 'import os\nos.system("ls")\n')
    finding = runner.invoke(cli, ["unsafe-calls", str(findings_repo), "--check"])
    assert finding.exit_code == 1
    assert "app.py:2:1  [shell] os.system" in finding.stdout

    clean_repo = tmp_path / "clean"
    _write(clean_repo, "app.py", "def ok():\n    return 1\n")
    clean = runner.invoke(cli, ["unsafe-calls", str(clean_repo)])
    assert clean.exit_code == 0
    assert "No unsafe call candidates found in 1 scanned Python file(s)." in clean.stdout
    clean_json = runner.invoke(cli, ["unsafe-calls", str(clean_repo), "--format", "json"])
    empty = json.loads(clean_json.stdout)
    assert empty["counts"]["findings"] == 0
    assert empty["findings"] == []
    assert runner.invoke(cli, ["unsafe-calls", str(clean_repo), "--check"]).exit_code == 0


def test_unsafe_call_cli_check_exits_two_for_partial_coverage_without_findings(tmp_path):
    repo = tmp_path / "partial"
    _write(repo, "broken.py", BROKEN_PY)
    runner = CliRunner()
    result = runner.invoke(cli, ["unsafe-calls", str(repo), "--format", "json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["counts"]["findings"] == 0
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    checked = runner.invoke(cli, ["unsafe-calls", str(repo), "--check"])
    assert checked.exit_code == 2


def test_unsafe_call_cli_requires_existing_directory(tmp_path):
    runner = CliRunner()
    result = runner.invoke(cli, ["unsafe-calls", str(tmp_path / "missing")])
    assert result.exit_code == 2
