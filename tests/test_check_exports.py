"""Static __all__ export checks: exported names must exist in the module."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.exports import (
    build_check_exports_report,
    serialize_exports,
)
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _repo(tmp_path):
    _write(
        tmp_path,
        "pkg/__init__.py",
        "from .core import answer\n\n__all__ = [\"answer\", \"missing\"]\n",
    )
    _write(tmp_path, "pkg/core.py", "answer = 42\n__all__ = (\"answer\",)\n")
    _write(tmp_path, "pkg/conditional.py", "try:\n    from os import path\nexcept ImportError:\n    path = None\n__all__ = [\"path\"]\n")
    _write(tmp_path, "pkg/nested.py", "def outer():\n    def inner():\n        return 1\n    return inner\n__all__ = [\"outer\", \"inner\"]\n")
    _write(tmp_path, "pkg/dynamic.py", "def make():\n    return []\n__all__ = make()\n")
    _write(tmp_path, "pkg/broken.py", "def broken(:\n    pass\n")
    _write(tmp_path, "main.py", "from pkg import answer\n\nprint(answer)\n")
    return tmp_path


def test_check_exports_reports_missing_names_and_skips_dynamic_all(tmp_path):
    report = build_check_exports_report(_project(_repo(tmp_path)))

    assert report.python_files == 7
    assert report.modules_checked == 4
    assert report.dynamic_all_skipped == 1
    assert [v.name for v in report.violations] == ["missing", "inner"]
    assert all("/" in v.path and v.line > 0 for v in report.violations)
    assert [v.path for v in report.violations] == ["pkg/__init__.py", "pkg/nested.py"]
    assert report.parse_errors and report.parse_errors[0]["path"] == "pkg/broken.py"
    assert report.partial is True

    payload = serialize_exports(report, "demo")
    assert payload["root"] == "demo"
    assert payload["counts"] == {
        "python_files": 7,
        "modules_checked": 4,
        "violations": 2,
        "dynamic_all_skipped": 1,
        "parse_errors": 1,
    }
    assert len(payload["violations"]) == 2
    assert "Static __all__" in payload["notes"]


def test_check_exports_literal_forms_and_imported_reexports(tmp_path):
    _write(
        tmp_path,
        "pkg/reexport.py",
        "from .core import answer\n__all__ = [\"answer\"]\n",
    )
    _write(tmp_path, "pkg/core.py", "def answer():\n    return 1\n")
    _write(tmp_path, "pkg/tuple.py", "__all__ = (\"answer\",)\nanswer = 1\n")
    _write(tmp_path, "pkg/annotated.py", "answer: int = 1\n__all__ = [\"answer\"]\n")
    _write(tmp_path, "pkg/empty.py", "__all__ = []\n")
    _write(tmp_path, "pkg/nonliteral.py", "__all__ = [name for name in ('a',)]\n")

    report = build_check_exports_report(_project(tmp_path))

    assert report.violations == []
    assert report.modules_checked == 4
    assert report.dynamic_all_skipped == 1
    assert report.partial is False


def test_check_exports_cli_text_json_and_check_exit_codes(tmp_path):
    repo = tmp_path / "repo"
    _write(repo, "pkg/__init__.py", "from .ok import ok\n__all__ = [\"ok\", \"gone\"]\n")
    _write(repo, "pkg/ok.py", "def ok():\n    return 1\n")
    runner = CliRunner()

    text = runner.invoke(cli, ["check-exports", str(repo)])
    assert text.exit_code == 0
    assert "undefined exported name" in text.output

    as_json = runner.invoke(cli, ["check-exports", str(repo), "--format", "json"])
    assert as_json.exit_code == 0
    payload = json.loads(as_json.output)
    assert payload["violations"] == [{"path": "pkg/__init__.py", "name": "gone", "line": 2}]
    assert payload["counts"]["violations"] == 1

    checked = runner.invoke(cli, ["check-exports", str(repo), "--check"])
    assert checked.exit_code == 1

    clean = tmp_path / "clean"
    _write(clean, "mod.py", "value = 1\n__all__ = [\"value\"]\n")
    clean_check = runner.invoke(cli, ["check-exports", str(clean), "--check"])
    assert clean_check.exit_code == 0

    broken = tmp_path / "broken"
    _write(broken, "bad.py", "def bad(:\n")
    partial_check = runner.invoke(cli, ["check-exports", str(broken), "--check"])
    assert partial_check.exit_code == 2
