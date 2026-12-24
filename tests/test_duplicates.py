"""Cross-file duplicate Python function bodies from real source files."""

import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "")
    _write(
        tmp_path,
        "pkg/first.py",
        "def normalize(value):\n"
        "    value = value.strip()\n"
        "    parts = value.split()\n"
        "    return ' '.join(parts)\n\n"
        "def local_only(value):\n"
        "    value = value.strip()\n"
        "    parts = value.split()\n"
        "    return ' '.join(parts)\n\n"
        "def local_only_again(value):\n"
        "    value = value.strip()\n"
        "    parts = value.split()\n"
        "    return ' '.join(parts)\n",
    )
    _write(
        tmp_path,
        "pkg/second.py",
        "def clean(value):\n"
        "    '''Different\n"
        "    multiline documentation.'''\n"
        "    value = value.strip()\n"
        "    parts = value.split()\n"
        "    return ' '.join(parts)\n\n"
        "def different(value):\n"
        "    value = value.strip()\n"
        "    parts = value.split()\n"
        "    return ','.join(parts)\n",
    )
    _write(
        tmp_path,
        "pkg/async_first.py",
        "async def fetch(client):\n"
        "    response = await client.get()\n"
        "    response.raise_for_status()\n"
        "    payload = response.json()\n"
        "    return payload\n",
    )
    _write(
        tmp_path,
        "pkg/async_second.py",
        "async def load(client):\n"
        "    response = await client.get()\n"
        "    response.raise_for_status()\n"
        "    payload = response.json()\n"
        "    return payload\n\n"
        "def short(value):\n"
        "    return value\n",
    )
    _write(tmp_path, "pkg/short_again.py", "def short_again(value):\n    return value\n")
    _write(tmp_path, "pkg/broken.py", "value = 1\ndef broken(:\n")
    _write(tmp_path, "pkg/browser.js", "function ignored() { return 1; }\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root, **kwargs):
    from repowiki.core.duplicates import build_duplicate_report, serialize_duplicates

    return serialize_duplicates(build_duplicate_report(_project(root)), "demo", **kwargs)


def test_duplicate_groups_require_identical_bodies_across_files(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"] == {
        "python_files": 6,
        "functions": 9,
        "duplicate_groups": 2,
        "duplicated_functions": 6,
        "parse_errors": 1,
    }
    sync = next(group for group in payload["groups"] if not group["is_async"])
    asynchronous = next(group for group in payload["groups"] if group["is_async"])
    assert sync["lines"] == 4
    assert [(item["path"], item["qualified_name"]) for item in sync["occurrences"]] == [
        ("pkg/first.py", "normalize"),
        ("pkg/first.py", "local_only"),
        ("pkg/first.py", "local_only_again"),
        ("pkg/second.py", "clean"),
    ]
    assert sync["occurrences"][0]["signature"] == "def normalize(value)"
    assert sync["occurrences"][-1]["signature"] == "def clean(value)"
    assert asynchronous["occurrences"][0]["is_async"] is True
    assert len({item["path"] for item in sync["occurrences"]}) == 2
    assert all("different" not in item["qualified_name"] for item in sync["occurrences"])
    assert "Exact AST bodies" in payload["notes"]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 2, "error": "invalid Python syntax"},
    ]


def test_compared_line_count_excludes_multiline_docstrings(tmp_path):
    from repowiki.core.duplicates import build_duplicate_report

    report = build_duplicate_report(_project(_repo(tmp_path)))
    documented = next(entry for entry in report.functions if entry.qualified_name == "clean")

    assert documented.line == 1 and documented.end_line == 6
    assert documented.lines == 4


def test_duplicate_threshold_limit_and_stable_fingerprint(tmp_path):
    repo = _repo(tmp_path)

    payload = _payload(repo, min_lines=1, limit=1)
    again = _payload(repo, min_lines=1, limit=1)

    assert payload["counts"]["duplicate_groups"] == 3
    assert payload["counts"]["matched"] == 3
    assert payload["counts"]["reported"] == 1
    assert len(payload["groups"]) == 1
    assert payload["truncated"] is True
    assert payload["groups"][0]["fingerprint"] == again["groups"][0]["fingerprint"]
    assert len(payload["groups"][0]["fingerprint"]) == 12
    higher = _payload(repo, min_lines=6)
    assert higher["counts"]["duplicate_groups"] == 0
    assert higher["groups"] == []


def test_duplicates_cli_json_text_and_invalid_bounds(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["duplicates", str(repo), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["counts"]["duplicate_groups"] == 2
    assert payload["groups"][0]["occurrences"][1]["path"] == "pkg/async_second.py"
    assert "Parse errors: 1 file(s) skipped." in result.stderr

    text = runner.invoke(cli, ["duplicates", str(repo), "--min-lines", "1", "--limit", "1"])
    assert text.exit_code == 0, text.output
    assert "1 duplicate group(s) shown" in text.stdout
    assert "pkg/async_first.py:1 fetch" in text.stdout
    assert "pkg/async_second.py:1 load" in text.stdout

    for args in (["--limit", "0"], ["--min-lines", "0"]):
        invalid = runner.invoke(cli, ["duplicates", str(repo), *args])
        assert invalid.exit_code == 2


def test_duplicates_route_returns_report_and_404(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from repowiki.core.cache import Cache
    from repowiki.core.models import ScanReport
    from repowiki.server import app as app_module
    from repowiki.server.models import ProjectInfo

    repo = _repo(tmp_path / "repo")
    project = _project(repo)
    project.coverage = ScanReport(candidates=2, kept=1)
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))

    with TestClient(app_module.create_app(static_dir=tmp_path / "missing")) as client:
        resp = client.get("/api/project/p1/duplicates")
        missing = client.get("/api/project/nope/duplicates")

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["root"] == "demo"
    assert payload["counts"]["duplicate_groups"] == 2
    assert payload["groups"][0]["occurrences"][0]["qualified_name"] == "fetch"
    assert payload["partial_coverage"].startswith("1 of 2 files")
    assert missing.status_code == 404
