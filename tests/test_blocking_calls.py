"""Static blocking-call audit, CLI output and parse errors."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.blocking_calls import (
    build_blocking_call_report,
    serialize_blocking_calls,
)
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


APP_PY = """\
import asyncio
import os
import subprocess
import time
import time as clock
from httpx import get as http_get
from time import sleep as snooze
import requests as req
import httpx

async def handler():
    time.sleep(1)
    clock.sleep(2)
    snooze(3)
    req.get("https://example.com")
    http_get("https://example.com")
    subprocess.run(["echo", "hi"])
    subprocess.Popen(["echo"]).wait()
    os.system("echo hi")
    input("name?")
    await asyncio.sleep(1)
    async with httpx.AsyncClient() as client:
        await client.get("https://example.com")

def sync_handler():
    time.sleep(1)

class Client:
    async def fetch(self):
        from urllib.request import urlopen
        urlopen("https://example.com")

    def plain(self):
        time.sleep(1)

    async def nested(self):
        def inner():
            time.sleep(1)
        async def child():
            time.sleep(2)
        lambda: time.sleep(3)
        inner()

async def with_default(x=time.sleep(1)):
    @dec(time.sleep(1))
    async def ignored():
        pass
    return x
"""

CLEAN_PY = """\
import asyncio
import httpx

async def clean():
    await asyncio.sleep(1)
    async with httpx.AsyncClient() as client:
        await client.get("https://example.com")
    def inner():
        time.sleep(1)
    lambda: time.sleep(2)
"""

BROKEN_PY = "async def broken(:\n"


def _repo(tmp_path):
    _write(tmp_path, "pkg/app.py", APP_PY)
    _write(tmp_path, "pkg/clean.py", CLEAN_PY)
    _write(tmp_path, "pkg/broken.py", BROKEN_PY)
    _write(tmp_path, "web/app.js", "async function run() { await fetch('/'); }\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_blocking_call_report_finds_async_scopes_and_skips_sync_scopes(tmp_path):
    payload = serialize_blocking_calls(
        build_blocking_call_report(_project(_repo(tmp_path))), "demo"
    )

    assert payload["counts"] == {
        "python_files": 3,
        "files_analyzed": 2,
        "findings": 11,
        "kinds": {
            "sleep": 4,
            "sync-http": 3,
            "blocking-subprocess": 3,
            "blocking-io": 1,
        },
        "parse_errors": 1,
    }
    assert payload["findings"] == [
        {"path": "pkg/app.py", "line": 12, "column": 5, "kind": "sleep", "function": "handler", "callee": "time.sleep"},
        {"path": "pkg/app.py", "line": 13, "column": 5, "kind": "sleep", "function": "handler", "callee": "time.sleep"},
        {"path": "pkg/app.py", "line": 14, "column": 5, "kind": "sleep", "function": "handler", "callee": "time.sleep"},
        {"path": "pkg/app.py", "line": 15, "column": 5, "kind": "sync-http", "function": "handler", "callee": "requests.get"},
        {"path": "pkg/app.py", "line": 16, "column": 5, "kind": "sync-http", "function": "handler", "callee": "httpx.get"},
        {"path": "pkg/app.py", "line": 17, "column": 5, "kind": "blocking-subprocess", "function": "handler", "callee": "subprocess.run"},
        {"path": "pkg/app.py", "line": 18, "column": 5, "kind": "blocking-subprocess", "function": "handler", "callee": "subprocess.Popen.wait"},
        {"path": "pkg/app.py", "line": 19, "column": 5, "kind": "blocking-subprocess", "function": "handler", "callee": "os.system"},
        {"path": "pkg/app.py", "line": 20, "column": 5, "kind": "blocking-io", "function": "handler", "callee": "input"},
        {"path": "pkg/app.py", "line": 31, "column": 9, "kind": "sync-http", "function": "Client.fetch", "callee": "urllib.request.urlopen"},
        {"path": "pkg/app.py", "line": 40, "column": 13, "kind": "sleep", "function": "Client.nested.child", "callee": "time.sleep"},
    ]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}
    ]
    assert "Popen(...).wait()/communicate()" in payload["notes"]


def test_blocking_call_cli_json_text_and_partial_stderr(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    json_result = runner.invoke(cli, ["blocking-calls", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    assert "Python parse skipped pkg/broken.py" in json_result.stderr
    payload = json.loads(json_result.stdout)
    assert payload["root"] == str(repo)
    assert payload["partial_coverage"] == "1 Python file(s) could not be parsed"
    assert payload["counts"]["findings"] == 11

    text_result = runner.invoke(cli, ["blocking-calls", str(repo)])
    assert text_result.exit_code == 0
    assert (
        "Blocking async call candidates: 11 finding(s) across 2 scanned Python file(s):"
        in text_result.stdout
    )
    assert "pkg/app.py:12:5  [sleep] time.sleep in handler" in text_result.stdout
    assert "Python parse skipped pkg/broken.py" in text_result.stderr


def test_blocking_call_cli_check_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()
    findings = runner.invoke(cli, ["blocking-calls", str(repo), "--check"])
    assert findings.exit_code == 1

    clean_repo = tmp_path / "clean"
    clean_repo.mkdir()
    _write(clean_repo, "app.py", CLEAN_PY)
    clean = runner.invoke(cli, ["blocking-calls", str(clean_repo), "--check"])
    assert clean.exit_code == 0
    clean_json = runner.invoke(cli, ["blocking-calls", str(clean_repo), "--format", "json"])
    assert json.loads(clean_json.stdout)["counts"]["findings"] == 0
    clean_text = runner.invoke(cli, ["blocking-calls", str(clean_repo)])
    assert "No blocking async call candidates found in 1 scanned Python file(s)." in clean_text.stdout

    partial_repo = tmp_path / "partial"
    partial_repo.mkdir()
    _write(partial_repo, "app.py", CLEAN_PY)
    _write(partial_repo, "broken.py", BROKEN_PY)
    partial = runner.invoke(cli, ["blocking-calls", str(partial_repo), "--check"])
    assert partial.exit_code == 2
    missing = runner.invoke(cli, ["blocking-calls", str(tmp_path / "missing")])
    assert missing.exit_code == 2
