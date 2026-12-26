"""Static Python docstring coverage report, CLI and exit codes."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", '"""Package init."""\n\n\ndef exported():\n    """Do it."""\n    return 1\n')
    _write(
        tmp_path,
        "pkg/models.py",
        "class Item:\n"
        '    """One item."""\n'
        "\n"
        "    def __init__(self, value):\n"
        "        self.value = value\n"
        "\n"
        "    def _hidden(self):\n"
        "        pass\n"
        "\n"
        "    @property\n"
        "    def label(self):\n"
        '        """Readable name."""\n'
        "        return str(self.value)\n"
        "\n"
        "    class Nested:\n"
        "        pass\n"
        "\n"
        "async def fetch():\n"
        "    pass\n"
        "\n"
        "def _private():\n"
        "    pass\n",
    )
    _write(
        tmp_path,
        "pkg/private_only.py",
        '"""Documented module."""\n\n\ndef _hidden():\n    pass\n\n\nclass _Internal:\n    pass\n',
    )
    _write(tmp_path, "pkg/broken.py", "def broken(:\n")
    _write(tmp_path, "web/app.js", "function ignored() { return 1; }\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root, **kwargs):
    from repowiki.core.docstrings import build_docstring_report, serialize_docstrings

    return serialize_docstrings(build_docstring_report(_project(root)), "demo", **kwargs)


def test_docstring_report_counts_public_modules_members_and_parse_errors(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"] == {
        "python_files": 4,
        "files_analyzed": 3,
        "modules_documented": 2,
        "modules_missing": 1,
        "definitions": 4,
        "definitions_documented": 3,
        "total": 7,
        "documented": 5,
        "missing": 2,
        "coverage": 0.7143,
        "parse_errors": 1,
    }
    assert payload["missing"] == [
        {"path": "pkg/models.py", "kind": "module", "name": "pkg/models.py", "line": 1},
        {"path": "pkg/models.py", "kind": "function", "name": "fetch", "line": 18},
    ]
    assert payload["parse_errors"] == [
        {"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"},
    ]
    assert "public" in payload["notes"].lower()
    assert "nested" in payload["notes"].lower()


def test_docstring_report_empty_docstrings_count_as_missing_and_all_clean_is_full(tmp_path):
    repo = tmp_path / "empty"
    repo.mkdir()
    _write(repo, "pkg/__init__.py", '""""""\n\nclass Public:\n    """Class."""\n\n    def run(self):\n        """Run it."""\n        return 1\n')
    payload = _payload(repo)
    assert payload["counts"]["modules_documented"] == 0
    assert payload["counts"]["modules_missing"] == 1
    assert payload["counts"]["definitions"] == 2
    assert payload["counts"]["definitions_documented"] == 2
    assert payload["missing"] == [
        {"path": "pkg/__init__.py", "kind": "module", "name": "pkg/__init__.py", "line": 1},
    ]

    clean = tmp_path / "clean"
    clean.mkdir()
    _write(clean, "clean.py", '"""Module."""\n\n\ndef run():\n    """Run it."""\n    return 1\n')
    payload = _payload(clean)
    assert payload["counts"]["coverage"] == 1.0
    assert payload["missing"] == []
    assert payload["counts"]["missing"] == 0

    blank = tmp_path / "blank"
    blank.mkdir()
    payload = _payload(blank)
    assert payload["counts"]["total"] == 0
    assert payload["counts"]["coverage"] == 1.0


def test_docstrings_cli_json_and_text(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    result = runner.invoke(cli, ["docstrings", str(repo), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["root"] == str(repo)
    assert payload["counts"]["missing"] == 2
    assert "pkg/broken.py" in result.stderr
    assert "could not be parsed" in payload["partial_coverage"]

    text = runner.invoke(cli, ["docstrings", str(repo)])
    assert text.exit_code == 0, text.output
    assert "Docstring coverage: 71.4% (5 of 7 documented) across 3 Python file(s)" in text.stdout
    assert "pkg/models.py:1  [module] pkg/models.py" in text.stdout
    assert "pkg/models.py:18  [function] fetch" in text.stdout
    assert "public top-level" in text.stdout.lower()


def test_docstrings_check_and_min_coverage_exit_codes(tmp_path):
    runner = CliRunner()
    repo = tmp_path / "repo"
    _write(
        repo,
        "app.py",
        '"""Module."""\n\n\ndef documented():\n    """Yes."""\n    return 1\n\n\ndef also_documented():\n    """Yes too."""\n    return 2\n\n\ndef missing():\n    pass\n',
    )
    clean = runner.invoke(cli, ["docstrings", str(repo), "--check", "--min-coverage", "75", "--format", "json"])
    assert clean.exit_code == 0, clean.output
    assert json.loads(clean.stdout)["counts"]["coverage"] == 0.75

    strict = runner.invoke(cli, ["docstrings", str(repo), "--check", "--min-coverage", "76", "--format", "json"])
    assert strict.exit_code == 1, strict.output
    assert json.loads(strict.stdout)["counts"]["missing"] == 1

    missing_flag = runner.invoke(cli, ["docstrings", str(repo), "--min-coverage", "50"])
    assert missing_flag.exit_code == 2
    assert "--min-coverage requires --check" in missing_flag.output

    bad_range = runner.invoke(cli, ["docstrings", str(repo), "--check", "--min-coverage", "101"])
    assert bad_range.exit_code == 2
    assert "between 0 and 100" in bad_range.output

    (repo / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    partial = runner.invoke(cli, ["docstrings", str(repo), "--check", "--min-coverage", "75", "--format", "json"])
    assert partial.exit_code == 2, partial.output
    assert "could not be parsed" in json.loads(partial.stdout)["partial_coverage"]

    (repo / "app.py").write_text('"""Module."""\n', encoding="utf-8")
    clean_but_partial = runner.invoke(cli, ["docstrings", str(repo), "--check", "--format", "json"])
    assert clean_but_partial.exit_code == 2, clean_but_partial.output
    assert json.loads(clean_but_partial.stdout)["missing"] == []
