import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.cache import Cache
from repowiki.core.models import ProjectContext
from repowiki.core.relative_imports import (
    build_relative_import_report,
    serialize_relative_imports,
)
from repowiki.core.scanner import scan_directory


def _repo(root, files):
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, bytes):
            path.write_bytes(body)
        else:
            path.write_text(body, encoding="utf-8")
    return root


def _check(repo, *options):
    return CliRunner().invoke(cli, ["relative-imports", str(repo), "--check", *options])


def test_relative_imports_reports_missing_modules_and_package_members(tmp_path):
    repo = _repo(tmp_path, {
        "pkg/entry.py": (
            "from .missing import value\n"
            "from . import absent\n"
            "from .present import missing_but_dynamic\n"
            "import third_party\n"
            "from another_third_party import value\n"
        ),
        "pkg/present.py": "value = 1\n",
    })

    result = _check(repo, "--format", "json")

    assert result.exit_code == 1, result.output + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "root": str(repo),
        "checked": 3,
        "unresolved": [
            {"path": "pkg/entry.py", "line": 1, "module": ".missing", "target": "pkg/missing", "reason": "not_found"},
            {"path": "pkg/entry.py", "line": 2, "module": ".absent", "target": "pkg/absent", "reason": "not_found"},
        ],
    }
    assert _check(repo, "--format", "json").stdout == result.stdout

    text = _check(repo)
    assert text.exit_code == 1
    assert "2 unresolved relative import target(s) in 3 checked" in text.stdout
    assert "pkg/entry.py:1  .missing -> pkg/missing" in text.stdout
    assert "pkg/entry.py:2  .absent -> pkg/absent" in text.stdout
    assert "third_party" not in text.stdout


def test_relative_imports_accepts_parent_empty_and_namespace_targets(tmp_path):
    repo = _repo(tmp_path, {
        "src/app/__init__.py": "",
        "src/app/api/routes.py": (
            "from ..services.users import get_user\n"
            "from ..services import users\n"
            "from .. import empty_module\n"
            "from ..namespace import anything\n"
            "from . import sibling\n"
            "from ..services.users import *\n"
            "from .. import native_module\n"
            "from .. import windows_native_module\n"
            "from .. import legacy_module\n"
        ),
        "src/app/api/sibling.py": "",
        "src/app/empty_module.py": "",
        "src/app/native_module.so": b"\x00\x7f\x01",
        "src/app/windows_native_module.pyd": b"\x00\x7f\x01",
        "src/app/legacy_module.pyc": b"\x00\x7f\x01",
        "src/app/services/__init__.py": "",
        "src/app/services/users.py": "def get_user(): ...\n",
        "src/app/namespace/__init__.py": "",
        "src/app/namespace/dynamic.py": "anything = 1\n",
    })
    (repo / "src/app/namespace/__init__.py").unlink()

    result = _check(repo, "--format", "json")

    assert result.exit_code == 0, result.output + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "root": str(repo), "checked": 9, "unresolved": [],
    }


def test_relative_imports_checks_imports_inside_functions_and_multiline_statements(tmp_path):
    repo = _repo(tmp_path, {
        "pkg/mod.py": (
            "def load():\n"
            "    from . import (\n"
            "        first,\n"
            "        second,\n"
            "    )\n"
            "    return first, second\n"
        ),
        "pkg/first.py": "value = 1\n",
    })

    result = _check(repo, "--format", "json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["unresolved"] == [
        {"path": "pkg/mod.py", "line": 2, "module": ".second", "target": "pkg/second", "reason": "not_found"},
    ]


def test_relative_imports_reports_targets_outside_the_repository(tmp_path):
    repo = _repo(tmp_path, {"entry.py": "from ..outside import value\n"})

    result = _check(repo, "--format", "json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["unresolved"] == [
        {"path": "entry.py", "line": 1, "module": "..outside", "target": "../outside", "reason": "outside_repository"},
    ]


def test_relative_imports_syntax_errors_are_incomplete_not_clean(tmp_path):
    repo = _repo(tmp_path, {
        "pkg/good.py": "from .present import value\n",
        "pkg/present.py": "value = 1\n",
        "pkg/broken.py": "value = 1\ndef not_closed(:\n",
    })

    result = _check(repo, "--format", "json")

    assert result.exit_code == 2
    payload = json.loads(result.stdout)
    assert payload["unresolved"] == [] and payload["checked"] == 1
    assert payload["errors"] == [{"path": "pkg/broken.py", "line": 2, "error": "invalid Python syntax"}]
    assert "1 Python file(s) could not be parsed" in payload["partial_coverage"]
    assert "Relative import parse skipped pkg/broken.py:2" in result.stderr


def test_relative_imports_known_findings_win_over_scan_and_parse_gaps(tmp_path):
    repo = _repo(tmp_path, {
        "pkg/entry.py": "from .missing import value\n",
        "pkg/broken.py": "def not_closed(:\n",
        "pkg/binary.py": b"\x00\x7f\x01" * 16,
    })

    result = _check(repo, "--format", "json")

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert len(payload["unresolved"]) == 1 and len(payload["errors"]) == 1
    assert "binary" in payload["partial_coverage"]
    assert "could not be parsed" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr


def test_relative_imports_view_mode_is_successful_and_clean_repo_passes_check(tmp_path):
    repo = _repo(tmp_path, {"pkg/mod.py": "from .missing import value\n"})
    view = CliRunner().invoke(cli, ["relative-imports", str(repo), "--format", "json"])
    assert view.exit_code == 0 and len(json.loads(view.stdout)["unresolved"]) == 1

    (repo / "pkg/missing.py").write_text("value = 1\n", encoding="utf-8")
    clean = _check(repo, "--format", "json")
    assert clean.exit_code == 0 and json.loads(clean.stdout) == {
        "root": str(repo), "checked": 1, "unresolved": [],
    }


def test_relative_imports_report_and_serializer_track_incomplete_coverage(tmp_path):
    repo = _repo(tmp_path, {
        "pkg/entry.py": "from .missing import value\n",
        "pkg/broken.py": "def broken(:\n",
    })
    report = build_relative_import_report(
        ProjectContext(name="demo", root=str(repo), files=scan_directory(str(repo)))
    )

    assert report.checked == 1
    assert report.unresolved == [{
        "path": "pkg/entry.py", "line": 1, "module": ".missing",
        "target": "pkg/missing", "reason": "not_found",
    }]
    assert report.errors == [{
        "path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax",
    }]
    assert report.partial_coverage == "1 Python file(s) could not be parsed"
    assert serialize_relative_imports(report, "demo") == {
        "root": "demo",
        "checked": 1,
        "unresolved": report.unresolved,
        "errors": report.errors,
        "partial_coverage": "1 Python file(s) could not be parsed",
    }


def test_relative_imports_route_returns_report_and_404(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from repowiki.server import app as app_module
    from repowiki.server.models import ProjectInfo

    repo = _repo(tmp_path / "repo", {
        "pkg/entry.py": "from .missing import value\n",
        "pkg/present.py": "value = 1\n",
    })
    project = ProjectContext(name="demo", root=str(repo), files=scan_directory(str(repo)))
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))

    with TestClient(app_module.create_app(static_dir=tmp_path / "missing")) as client:
        resp = client.get("/api/project/p1/relative-imports")
        missing = client.get("/api/project/nope/relative-imports")

    assert resp.status_code == 200
    assert resp.json() == {
        "root": "demo",
        "checked": 1,
        "unresolved": [{
            "path": "pkg/entry.py", "line": 1, "module": ".missing",
            "target": "pkg/missing", "reason": "not_found",
        }],
    }
    assert missing.status_code == 404
