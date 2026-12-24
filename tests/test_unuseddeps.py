"""Declared dependencies that no scanned source file imports."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.unuseddeps import (
    _parse_pyproject_fallback,
    build_unused_deps_report,
    serialize_unused_deps,
)


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _repo(tmp_path):
    _write(
        tmp_path,
        "pyproject.toml",
        "[project]\n"
        'name = "demo"\n'
        "dependencies = [\n"
        '  "click>=8.0",\n'
        '  "python-dotenv>=1.0",\n'
        '  "requests>=2.0",  # never imported\n'
        "]\n\n"
        "[project.optional-dependencies]\n"
        'dev = ["pytest>=7.0", "ruff>=0.4"]\n',
    )
    _write(
        tmp_path,
        "requirements.txt",
        "# runtime\n"
        "flask==3.0\n"
        "networkx>=3\n"
        "-e .\n",
    )
    _write(tmp_path, "requirements-dev.txt", "pytest>=7\n")
    _write(
        tmp_path,
        "frontend/package.json",
        json.dumps({
            "name": "demo-frontend",
            "dependencies": {"react": "^18.0.0", "lodash": "^4.17.0"},
            "devDependencies": {"vite": "^5.0.0"},
        }),
    )
    _write(
        tmp_path,
        "app/main.py",
        "import click\n"
        "import networkx as nx\n"
        "from dotenv import load_dotenv\n"
        "from flask import Flask\n\n"
        "def run():\n"
        "    load_dotenv()\n"
        "    return click, nx, Flask\n",
    )
    _write(
        tmp_path,
        "frontend/src/app.tsx",
        "import React from 'react';\n"
        "import { helper } from './helper';\n"
        "export const App = () => <div>{helper(React)}</div>;\n",
    )
    _write(tmp_path, "tests/test_app.py", "import pytest\n\ndef test_run():\n    assert pytest\n")
    return tmp_path


def test_unused_deps_reports_runtime_declared_but_unimported(tmp_path):
    report = build_unused_deps_report(_project(_repo(tmp_path)))

    assert report.manifests == 4
    payload = serialize_unused_deps(report, str(tmp_path))
    assert payload["include_dev"] is False
    assert payload["unused"] == [
        {
            "name": "lodash",
            "manifest": "frontend/package.json",
            "group": "dependencies",
            "requirement": "^4.17.0",
        },
        {
            "name": "requests",
            "manifest": "pyproject.toml",
            "group": "project",
            "requirement": "requests>=2.0",
        },
    ]
    assert payload["counts"] == {
        "manifests": 4,
        "declared": 11,
        "considered": 7,
        "unused": 2,
        "python_files": 2,
        "js_files": 1,
        "errors": 0,
    }
    assert payload["errors"] == []


def test_unused_deps_include_dev_adds_optional_and_dev_groups(tmp_path):
    report = build_unused_deps_report(_project(_repo(tmp_path)), include_dev=True)
    payload = serialize_unused_deps(report, str(tmp_path), include_dev=True)

    names = {(entry["manifest"], entry["group"], entry["name"]) for entry in payload["unused"]}
    assert names == {
        ("frontend/package.json", "dependencies", "lodash"),
        ("frontend/package.json", "devDependencies", "vite"),
        ("pyproject.toml", "project", "requests"),
        ("pyproject.toml", "optional:dev", "ruff"),
    }
    # pytest is imported by the test file, so it is not a candidate in either mode
    assert all(entry["name"] != "pytest" for entry in payload["unused"])
    assert payload["include_dev"] is True
    assert payload["counts"]["considered"] == 11
    assert payload["counts"]["unused"] == 4


def test_unused_deps_handles_nested_imports_js_forms_and_scope(tmp_path):
    _write(
        tmp_path,
        "package.json",
        json.dumps({
            "dependencies": {
                "@scope/pkg": "1.0.0",
                "axios": "1.0.0",
                "zod": "3.0.0",
            },
        }),
    )
    _write(
        tmp_path,
        "src/a.mts",
        "import { thing } from \"@scope/pkg/sub/path\";\n"
        "import axios from 'axios';\n"
        "const z = import('zod');\n"
        "import './side-effect';\n",
    )
    _write(
        tmp_path,
        "pkg/pyproject.toml",
        '[project]\nname = "sub"\ndependencies = ["pyyaml>=6", "attrs>=23", "tomli>=2; python_version < \\"3.11\\""]\n',
    )
    _write(
        tmp_path,
        "pkg/mod.py",
        "import yaml\n"
        "import tomli\n"
        "try:\n"
        "    import attr\n"
        "except ImportError:\n"
        "    attr = None\n",
    )
    payload = serialize_unused_deps(build_unused_deps_report(_project(tmp_path)), str(tmp_path))

    assert payload["unused"] == []
    assert payload["counts"] == {
        "manifests": 2,
        "declared": 6,
        "considered": 6,
        "unused": 0,
        "python_files": 1,
        "js_files": 1,
        "errors": 0,
    }


def test_unused_deps_reports_parse_errors_without_hiding_other_manifests(tmp_path):
    _write(tmp_path, "package.json", "{not json")
    _write(tmp_path, "pyproject.toml", '[project]\ndependencies = ["click>=8"]\n')
    _write(tmp_path, "only.py", "x = 1\n")
    report = build_unused_deps_report(_project(tmp_path))
    payload = serialize_unused_deps(report, str(tmp_path))

    assert payload["unused"] == [
        {"name": "click", "manifest": "pyproject.toml", "group": "project", "requirement": "click>=8"},
    ]
    assert payload["counts"]["errors"] == 1
    assert payload["errors"][0]["path"] == "package.json"
    assert payload["errors"][0]["kind"] == "manifest"


def test_unused_deps_source_parse_error_is_reported(tmp_path):
    _write(tmp_path, "pyproject.toml", '[project]\ndependencies = ["click>=8"]\n')
    _write(tmp_path, "broken.py", "def broken(:\n")
    payload = serialize_unused_deps(build_unused_deps_report(_project(tmp_path)), str(tmp_path))
    assert payload["counts"]["errors"] == 1
    assert payload["errors"][0]["kind"] == "source"
    assert payload["errors"][0]["path"] == "broken.py"


def test_unused_deps_no_manifests_is_empty_clean(tmp_path):
    _write(tmp_path, "app.py", "print('hi')\n")
    report = build_unused_deps_report(_project(tmp_path))
    payload = serialize_unused_deps(report, str(tmp_path))
    assert payload["unused"] == []
    assert payload["counts"] == {
        "manifests": 0,
        "declared": 0,
        "considered": 0,
        "unused": 0,
        "python_files": 1,
        "js_files": 0,
        "errors": 0,
    }


def test_pyproject_fallback_parses_arrays_with_comments():
    text = (
        "[project]\n"
        'name = "demo"\n'
        "dependencies = [\n"
        '  "click>=8", # comment with ] and "quote"\n'
        "  'requests>=2',\n"
        "]\n"
        "[project.optional-dependencies]\n"
        'dev = ["pytest>=7"]\n'
        'docs = []\n'
    )
    assert _parse_pyproject_fallback(text) == [
        ("project", "click>=8"),
        ("project", "requests>=2"),
        ("optional:dev", "pytest>=7"),
    ]


def _unused_deps_cli(repo, *args):
    return CliRunner().invoke(cli, ["unused-deps", str(repo), *args])


def test_unused_deps_cli_json_text_and_check_exit(tmp_path):
    repo = _repo(tmp_path)
    as_json = _unused_deps_cli(repo, "--format", "json")
    assert as_json.exit_code == 0, as_json.output
    payload = json.loads(as_json.stdout)
    assert [entry["name"] for entry in payload["unused"]] == ["lodash", "requests"]
    assert not as_json.stderr

    text = _unused_deps_cli(repo)
    assert text.exit_code == 0, text.output
    assert "2 declared dependency candidate(s) never imported" in text.stdout
    assert "frontend/package.json [dependencies] lodash" in text.stdout
    assert "pyproject.toml [project] requests" in text.stdout
    assert "Static import scan only" in text.stdout

    checked = _unused_deps_cli(repo, "--check")
    assert checked.exit_code == 1
    dev_checked = _unused_deps_cli(repo, "--include-dev", "--check")
    assert dev_checked.exit_code == 1

    clean = tmp_path / "clean"
    _write(clean, "pyproject.toml", '[project]\ndependencies = ["click>=8"]\n')
    _write(clean, "app.py", "import click\n")
    ok = _unused_deps_cli(clean, "--check")
    assert ok.exit_code == 0
    assert "No unused dependencies" in ok.stdout


def test_unused_deps_cli_errors_exit_2_on_check(tmp_path):
    repo = tmp_path / "broken"
    _write(repo, "package.json", "{not json")
    result = _unused_deps_cli(repo, "--check")
    assert result.exit_code == 2
    assert "package.json" in result.stderr
    assert "package.json" in result.stdout
