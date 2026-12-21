import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli


def _unused_imports(repo, *args):
    return CliRunner().invoke(cli, ["unused-imports", str(repo), *args])


def _repo(tmp_path, source, extra=None):
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    for name, text in (extra or {}).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_unused_imports_reports_json_and_text(tmp_path):
    repo = _repo(
        tmp_path,
        "import os\n"
        "from pathlib import Path\n"
        "def main():\n"
        "    return os.name\n"
        "main()\n",
    )

    result = _unused_imports(repo, "--format", "json")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "root": str(repo),
        "unused": [
            {
                "path": "app.py", "name": "Path", "source": "from pathlib import Path",
                "kind": "from", "line": 2,
            },
        ],
        "counts": {
            "python_files": 1, "imports": 2, "unused": 1,
            "skipped_files": 0, "parse_errors": 0,
        },
        "parse_errors": [],
    }

    text = _unused_imports(repo)
    assert text.exit_code == 0 and not text.stderr
    assert "1 unused import(s) across 2 import binding(s) in 1 Python file(s):" in text.stdout
    assert "  app.py:2  from pathlib import Path  (bound as Path)" in text.stdout
    assert "Static Python name loads only" in text.stdout


def test_unused_imports_clean_repo_text_and_json(tmp_path):
    repo = _repo(tmp_path, "import os\nprint(os.name)\n")
    result = _unused_imports(repo, "--format", "json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["unused"] == []
    assert payload["counts"]["imports"] == 1

    text = _unused_imports(repo)
    assert text.exit_code == 0
    assert "No unused imports in 1 import binding(s) across 1 Python file(s)." in text.stdout


@pytest.mark.parametrize("has_unused,partial,parse_error,exit_code", [
    (False, False, False, 0),
    (False, True, False, 2),
    (False, False, True, 2),
    (True, False, False, 1),
    (True, True, False, 1),
    (True, False, True, 1),
])
def test_unused_imports_check_exit_codes(tmp_path, has_unused, partial, parse_error, exit_code):
    source = "import unused\n" if has_unused else "import os\nprint(os.name)\n"
    extra = {}
    if partial:
        extra["binary.py"] = ""
    repo = _repo(tmp_path, source, extra)
    if partial:
        (repo / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    if parse_error:
        (repo / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    result = _unused_imports(repo, "--check", "--format", "json")
    assert result.exit_code == exit_code, result.output
    payload = json.loads(result.stdout)
    assert bool(payload["unused"]) == has_unused
    if partial:
        assert "Partial coverage:" in result.stderr
        assert "binary" in payload["partial_coverage"]
    if parse_error:
        assert "broken.py" in result.stderr
        assert payload["parse_errors"]
        assert "could not be parsed" in payload["partial_coverage"]
    if not partial and not parse_error:
        assert result.stderr == "" and "partial_coverage" not in payload

    if (partial or parse_error) and not has_unused:
        inspection = _unused_imports(repo)
        assert inspection.exit_code == 0
        assert "No unused imports" in inspection.stdout
