"""Static Python class inheritance: local bases resolved from the scanned AST."""

import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.inheritance import build_inheritance_report, serialize_inheritance
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "")
    _write(tmp_path, "pkg/base.py", "class Animal:\n    pass\n")
    _write(tmp_path, "pkg/dog.py", "from .base import Animal\n\n\nclass Dog(Animal):\n    pass\n")
    _write(tmp_path, "pkg/cat.py", "from pkg import base\n\n\nclass Cat(base.Animal):\n    pass\n")
    _write(tmp_path, "pkg/mixins.py", "class Swimmer:\n    pass\n")
    _write(
        tmp_path, "pkg/puppy.py",
        "from .dog import Dog\nfrom .mixins import Swimmer\n\n\nclass Puppy(Dog, Swimmer):\n    pass\n",
    )
    _write(tmp_path, "pkg/aliased.py", "from .base import Animal as A\n\n\nclass Lizard(A):\n    pass\n")
    _write(
        tmp_path, "pkg/modalias.py",
        "import pkg.base as b\n\n\nclass Frog(b.Animal):\n    pass\n",
    )
    _write(tmp_path, "pkg/unrelated.py", "class Platypus(UnknownBase):\n    pass\n")
    _write(tmp_path, "pkg/hidden.py", "class Hidden:\n    pass\n")
    _write(tmp_path, "pkg/noimport.py", "class Lonely(Hidden):\n    pass\n")
    _write(
        tmp_path, "pkg/samefile.py",
        "class Base:\n    pass\n\n\nclass LocalBase:\n    pass\n\n\n"
        "class LocalChild(LocalBase):\n    pass\n\n\n"
        "class Outer:\n    class Inner(Base):\n        pass\n",
    )
    _write(tmp_path, "pkg/broken.py", "class Broken(:\n")
    return tmp_path


def _by_id(payload):
    return {f"{entry['path']}:{entry['qualified_name']}": entry for entry in payload["classes"]}


def test_resolves_same_file_and_cross_file_bases(tmp_path):
    payload = serialize_inheritance(build_inheritance_report(_project(_repo(tmp_path))), "demo")
    classes = _by_id(payload)

    assert classes["pkg/dog.py:Dog"]["resolved_bases"] == ["pkg/base.py:Animal"]
    assert classes["pkg/cat.py:Cat"]["resolved_bases"] == ["pkg/base.py:Animal"]
    assert classes["pkg/aliased.py:Lizard"]["resolved_bases"] == ["pkg/base.py:Animal"]
    assert classes["pkg/modalias.py:Frog"]["resolved_bases"] == ["pkg/base.py:Animal"]
    assert classes["pkg/samefile.py:LocalChild"]["resolved_bases"] == ["pkg/samefile.py:LocalBase"]
    assert classes["pkg/samefile.py:Outer.Inner"]["resolved_bases"] == ["pkg/samefile.py:Base"]


def test_multiple_inheritance_resolves_every_local_base(tmp_path):
    payload = serialize_inheritance(build_inheritance_report(_project(_repo(tmp_path))), "demo")
    classes = _by_id(payload)

    assert classes["pkg/puppy.py:Puppy"]["bases"] == ["Dog", "Swimmer"]
    assert classes["pkg/puppy.py:Puppy"]["resolved_bases"] == [
        "pkg/dog.py:Dog",
        "pkg/mixins.py:Swimmer",
    ]
    assert classes["pkg/puppy.py:Puppy"]["unresolved_bases"] == []


def test_unimported_or_third_party_bases_stay_unresolved(tmp_path):
    payload = serialize_inheritance(build_inheritance_report(_project(_repo(tmp_path))), "demo")
    classes = _by_id(payload)

    assert classes["pkg/unrelated.py:Platypus"]["resolved_bases"] == []
    assert classes["pkg/unrelated.py:Platypus"]["unresolved_bases"] == ["UnknownBase"]
    assert classes["pkg/noimport.py:Lonely"]["resolved_bases"] == []
    assert classes["pkg/noimport.py:Lonely"]["unresolved_bases"] == ["Hidden"]


def test_counts_and_parse_errors(tmp_path):
    payload = serialize_inheritance(build_inheritance_report(_project(_repo(tmp_path))), "demo")

    assert payload["root"] == "demo"
    assert payload["counts"]["python_files"] == 12
    assert payload["counts"]["parse_errors"] == 1
    assert payload["counts"]["resolved_bases"] == 8
    assert payload["counts"]["unresolved_bases"] == 2
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"},
    ]


def test_inheritance_cli_json_text(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["inheritance", str(repo), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["counts"]["resolved_bases"] == 8
    assert _by_id(payload)["pkg/dog.py:Dog"]["resolved_bases"] == ["pkg/base.py:Animal"]

    text = runner.invoke(cli, ["inheritance", str(repo)])
    assert text.exit_code == 0, text.output
    assert "pkg/dog.py:Dog -> pkg/base.py:Animal" in text.stdout
    assert "Unresolved base expressions: 2" in text.stdout
    assert "Parse errors: 1 file(s) skipped." in text.stderr


def test_inheritance_empty_repo(tmp_path):
    _write(tmp_path, "only.py", "value = 1\n")
    runner = CliRunner()

    result = runner.invoke(cli, ["inheritance", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "No resolved local class inheritance across 1 Python file(s)." in result.stdout
    assert "Unresolved base expressions: 0" in result.stdout


def test_inheritance_route_returns_report_and_404(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from repowiki.core.cache import Cache
    from repowiki.server import app as app_module
    from repowiki.server.models import ProjectInfo

    repo = _repo(tmp_path / "repo")
    project = _project(repo)
    monkeypatch.setitem(app_module._projects, "p1", {
        "info": ProjectInfo(id="p1", name="demo", status="done"),
        "wiki": None,
        "project": project,
        "progress": [],
    })
    monkeypatch.setattr(app_module, "Cache", lambda: Cache(tmp_path / "cache.db"))

    with TestClient(app_module.create_app(static_dir=tmp_path / "missing")) as client:
        resp = client.get("/api/project/p1/inheritance")
        missing = client.get("/api/project/nope/inheritance")

    assert resp.status_code == 200
    payload = resp.json()
    assert payload["root"] == "demo"
    assert payload["counts"]["resolved_bases"] == 8
    assert _by_id(payload)["pkg/cat.py:Cat"]["resolved_bases"] == ["pkg/base.py:Animal"]
    assert missing.status_code == 404
