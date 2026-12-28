"""Static Python exception-handler audit, CLI output and parse errors."""

import json
import sys

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.exceptions import build_exception_report, serialize_exceptions
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


HANDLERS = """\
def work():
    return 1

def audit():
    try:
        work()
    except:
        pass
    try:
        work()
    except Exception as exc:
        return exc
    try:
        work()
    except (ValueError, KeyError):
        raise
    try:
        work()
    except ValueError:
        pass
    try:
        work()
    except BaseException as exc:
        pass
    try:
        work()
    except (TypeError, Exception):
        return None
    try:
        work()
    except builtins.Exception:
        log()
    try:
        work()
    except ValueError:
        ...

def outer():
    def inner():
        try:
            work()
        except:
            pass
    return inner
"""

CLEAN = """\
def clean():
    try:
        return work()
    except ValueError:
        raise
"""


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "VALUE = 1\n")
    _write(tmp_path, "pkg/handlers.py", HANDLERS)
    _write(tmp_path, "pkg/clean.py", CLEAN)
    _write(tmp_path, "pkg/broken.py", "def broken(:\n")
    _write(tmp_path, "web/app.js", "try { run(); } catch (e) {}\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root):
    return serialize_exceptions(build_exception_report(_project(root)), "demo")


def test_exception_report_classifies_handlers_and_parse_errors(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"] == {
        "python_files": 4,
        "files_analyzed": 3,
        "handlers": 10,
        "flagged": 7,
        "bare": 2,
        "broad": 4,
        "pass_only": 4,
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/handlers.py", "line": 7, "exception": None, "kinds": ["bare", "pass-only"]},
        {"path": "pkg/handlers.py", "line": 11, "exception": "Exception", "kinds": ["broad"]},
        {"path": "pkg/handlers.py", "line": 19, "exception": "ValueError", "kinds": ["pass-only"]},
        {"path": "pkg/handlers.py", "line": 23, "exception": "BaseException", "kinds": ["broad", "pass-only"]},
        {"path": "pkg/handlers.py", "line": 27, "exception": "(TypeError, Exception)", "kinds": ["broad"]},
        {"path": "pkg/handlers.py", "line": 31, "exception": "builtins.Exception", "kinds": ["broad"]},
        {"path": "pkg/handlers.py", "line": 42, "exception": None, "kinds": ["bare", "pass-only"]},
    ]
    assert payload["parse_errors"][0]["path"] == "pkg/broken.py"


def test_exception_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["exceptions", str(repo), "--format", "json"])
    assert result.exit_code == 0
    assert "Partial coverage" not in result.stdout
    assert "pkg/broken.py" in result.stderr
    payload = json.loads(result.stdout)
    assert payload["root"] == str(repo)
    assert payload["counts"]["flagged"] == 7
    assert payload["counts"]["bare"] == 2
    assert "could not be parsed" in payload["partial_coverage"]

    text = runner.invoke(cli, ["exceptions", str(repo)])
    assert text.exit_code == 0
    assert "10 handler(s) across 3 Python file(s); 7 flagged" in text.stdout
    assert "[bare, pass-only]  except:" in text.stdout
    assert "[broad, pass-only]  except BaseException:" in text.stdout
    assert "No bare, broad or pass-only" not in text.stdout


def test_exception_report_without_findings(tmp_path):
    _write(tmp_path, "ok.py", "def safe():\n    try:\n        work()\n    except ValueError:\n        raise\n")
    payload = _payload(tmp_path)

    assert payload["counts"]["handlers"] == 1
    assert payload["counts"]["flagged"] == 0
    assert payload["findings"] == []
    result = CliRunner().invoke(cli, ["exceptions", str(tmp_path)])
    assert result.exit_code == 0
    assert "No bare, broad or pass-only handlers found." in result.stdout


@pytest.mark.skipif(sys.version_info < (3, 11), reason="except* requires Python 3.11")
def test_exception_report_includes_except_star(tmp_path):
    _write(tmp_path, "star.py", "try:\n    work()\nexcept* ValueError:\n    pass\n")
    payload = _payload(tmp_path)

    assert payload["counts"]["handlers"] == 1
    assert payload["findings"] == [
        {"path": "star.py", "line": 3, "exception": "ValueError", "kinds": ["pass-only"]},
    ]
