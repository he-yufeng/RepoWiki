"""Static mutable default argument audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.mutable_defaults import build_mutable_defaults_report, serialize_mutable_defaults
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
from collections import Counter, OrderedDict, defaultdict, deque as queue
import collections as coll


def basic(items=[], mapping={}, tags=set(), data=bytearray()):
    return items


def constructors(a=list(), b=dict(), c=set(), d=bytearray(), e=queue(), f=defaultdict(list), g=OrderedDict(), h=Counter(), i=coll.deque()):
    return a


def posonly(a=[], /, b={}, *, c=set()):
    return a


async def async_defaults(a=[1, 2], *, b={"k": "v"}, c=[x for x in range(2)], d={x for x in range(2)}, e={x: x for x in range(2)}):
    return a


def safe(a=None, b=0, c="x", d=(1, 2), e=frozenset(), f=tuple(), g=float("nan")):
    return a
"""

CLEAN_PY = """\
def ok(a=None, b=0, c="x", d=(1, 2)):
    return a
"""

BROKEN_PY = "def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_mutable_default_report_collects_kinds_and_parse_errors(tmp_path):
    payload = serialize_mutable_defaults(build_mutable_defaults_report(_project(_repo(tmp_path))), "demo")

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "findings": 21,
        "kinds": {
            "list": 5,
            "dict": 5,
            "set": 4,
            "bytearray": 2,
            "deque": 2,
            "defaultdict": 1,
            "ordereddict": 1,
            "counter": 1,
        },
        "parse_errors": 1,
    }
    compact = [
        (item["path"], item["line"], item["function"], item["argument"], item["kind"])
        for item in payload["findings"]
    ]
    assert compact == [
        ("pkg/app.py", 5, "basic", "items", "list"),
        ("pkg/app.py", 5, "basic", "mapping", "dict"),
        ("pkg/app.py", 5, "basic", "tags", "set"),
        ("pkg/app.py", 5, "basic", "data", "bytearray"),
        ("pkg/app.py", 9, "constructors", "a", "list"),
        ("pkg/app.py", 9, "constructors", "b", "dict"),
        ("pkg/app.py", 9, "constructors", "c", "set"),
        ("pkg/app.py", 9, "constructors", "d", "bytearray"),
        ("pkg/app.py", 9, "constructors", "e", "deque"),
        ("pkg/app.py", 9, "constructors", "f", "defaultdict"),
        ("pkg/app.py", 9, "constructors", "g", "ordereddict"),
        ("pkg/app.py", 9, "constructors", "h", "counter"),
        ("pkg/app.py", 9, "constructors", "i", "deque"),
        ("pkg/app.py", 13, "posonly", "a", "list"),
        ("pkg/app.py", 13, "posonly", "b", "dict"),
        ("pkg/app.py", 13, "posonly", "c", "set"),
        ("pkg/app.py", 17, "async_defaults", "a", "list"),
        ("pkg/app.py", 17, "async_defaults", "b", "dict"),
        ("pkg/app.py", 17, "async_defaults", "c", "list"),
        ("pkg/app.py", 17, "async_defaults", "d", "set"),
        ("pkg/app.py", 17, "async_defaults", "e", "dict"),
    ]
    assert payload["findings"][0]["column"] == 17
    assert all(item["column"] > 0 for item in payload["findings"])
    assert payload["parse_errors"] == [{"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}]
    assert "mutable list, dict and set literals" in payload["notes"]


def test_mutable_default_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["mutable-defaults", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 21

    text_result = runner.invoke(cli, ["mutable-defaults", str(repo)])
    assert text_result.exit_code == 0
    assert "Mutable default arguments: 21 finding(s) across 2 scanned file(s):" in text_result.stdout
    assert "pkg/app.py:5:17  [list] basic(items)" in text_result.stdout
    assert "pkg/app.py:17:" in text_result.stdout and "async_defaults(a)" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_mutable_default_cli_check_and_clean_repository(tmp_path):
    runner = CliRunner()
    findings_repo = tmp_path / "findings"
    _write(findings_repo, "app.py", "def f(a=[]):\n    return a\n")
    finding = runner.invoke(cli, ["mutable-defaults", str(findings_repo), "--check"])
    assert finding.exit_code == 1
    assert "app.py:1:9  [list] f(a)" in finding.stdout

    clean_repo = tmp_path / "clean"
    _write(clean_repo, "app.py", "def ok(a=None, b=(1, 2)):\n    return a\n")
    clean = runner.invoke(cli, ["mutable-defaults", str(clean_repo)])
    assert clean.exit_code == 0
    assert "No mutable default arguments found in 1 scanned file(s)." in clean.stdout
    clean_json = runner.invoke(cli, ["mutable-defaults", str(clean_repo), "--format", "json"])
    empty = json.loads(clean_json.stdout)
    assert empty["counts"]["findings"] == 0
    assert empty["findings"] == []
    assert runner.invoke(cli, ["mutable-defaults", str(clean_repo), "--check"]).exit_code == 0


def test_mutable_default_cli_check_exits_two_for_partial_coverage_without_findings(tmp_path):
    repo = tmp_path / "partial"
    _write(repo, "broken.py", BROKEN_PY)
    runner = CliRunner()
    result = runner.invoke(cli, ["mutable-defaults", str(repo), "--format", "json"])
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["counts"]["findings"] == 0
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    checked = runner.invoke(cli, ["mutable-defaults", str(repo), "--check"])
    assert checked.exit_code == 2


def test_mutable_default_cli_requires_existing_directory(tmp_path):
    runner = CliRunner()
    result = runner.invoke(cli, ["mutable-defaults", str(tmp_path / "missing")])
    assert result.exit_code == 2
