"""Static weak-hash audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.weak_hashes import build_weak_hash_report, serialize_weak_hashes


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
import hashlib
import hashlib as h
from hashlib import md5 as md5_alias
from hashlib import new
from hashlib import sha256

hashlib.md5(b"a")
h.sha1(b"b")
md5_alias(b"c")
new("md5")
hashlib.new("SHA1")
hashlib.new(name="md5")
hashlib.md5(b"safe", usedforsecurity=False)
hashlib.new("md5", usedforsecurity=False)
hashlib.sha256(b"ok")
sha256(b"ok")
h.new("sha256")
# hashlib.md5(b"comment")
TEXT = "hashlib.sha1('string')"
obj.md5(b"other")


def dynamic(name):
    return hashlib.new(name)


flag = False
hashlib.md5(b"x", usedforsecurity=flag)
"""

CLEAN_PY = """\
import hashlib

value = hashlib.sha256(b"ok")
TEXT = "hashlib.md5('text')"
"""

BROKEN_PY = "def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    _write(tmp_path, "web/app.js", "hashlib.md5('ignored');\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_weak_hash_report_collects_constructors_and_aliases(tmp_path):
    payload = serialize_weak_hashes(build_weak_hash_report(_project(_repo(tmp_path))), "demo")

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "findings": 7,
        "algorithms": {"md5": 5, "sha1": 2},
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/app.py", "line": 7, "column": 1, "algorithm": "md5", "function": "hashlib.md5"},
        {"path": "pkg/app.py", "line": 8, "column": 1, "algorithm": "sha1", "function": "hashlib.sha1"},
        {"path": "pkg/app.py", "line": 9, "column": 1, "algorithm": "md5", "function": "hashlib.md5"},
        {"path": "pkg/app.py", "line": 10, "column": 1, "algorithm": "md5", "function": "hashlib.new"},
        {"path": "pkg/app.py", "line": 11, "column": 1, "algorithm": "sha1", "function": "hashlib.new"},
        {"path": "pkg/app.py", "line": 12, "column": 1, "algorithm": "md5", "function": "hashlib.new"},
        {"path": "pkg/app.py", "line": 28, "column": 1, "algorithm": "md5", "function": "hashlib.md5"},
    ]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}
    ]
    assert "usedforsecurity=False" in payload["notes"]


def test_weak_hash_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["weak-hashes", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 7

    text_result = runner.invoke(cli, ["weak-hashes", str(repo)])
    assert text_result.exit_code == 0
    assert "Weak hash candidates: 7 finding(s) across 2 scanned Python file(s):" in text_result.stdout
    assert "pkg/app.py:7:1  [md5] hashlib.md5" in text_result.stdout
    assert "pkg/app.py:11:1  [sha1] hashlib.new" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_weak_hash_cli_check_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    findings = runner.invoke(cli, ["weak-hashes", str(repo), "--check"])
    assert findings.exit_code == 1

    clean_repo = tmp_path / "clean"
    clean_repo.mkdir()
    _write(clean_repo, "app.py", CLEAN_PY)
    clean = runner.invoke(cli, ["weak-hashes", str(clean_repo), "--check"])
    assert clean.exit_code == 0
    clean_json = runner.invoke(cli, ["weak-hashes", str(clean_repo), "--format", "json"])
    assert json.loads(clean_json.stdout)["counts"]["findings"] == 0

    partial_repo = tmp_path / "partial"
    partial_repo.mkdir()
    _write(partial_repo, "app.py", CLEAN_PY)
    _write(partial_repo, "broken.py", BROKEN_PY)
    partial = runner.invoke(cli, ["weak-hashes", str(partial_repo), "--check"])
    assert partial.exit_code == 2
    missing = runner.invoke(cli, ["weak-hashes", str(tmp_path / "missing")])
    assert missing.exit_code == 2
