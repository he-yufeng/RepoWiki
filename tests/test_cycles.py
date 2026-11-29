"""Exercise cycle reporting with real local import graphs."""

import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli


def _repo(tmp_path, files):
    src = tmp_path / "src"
    src.mkdir()
    for name, imports in files.items():
        (src / name).write_text(imports, encoding="utf-8")
    return tmp_path


def _cycles(repo, *args):
    return CliRunner().invoke(cli, ["cycles", str(repo), *args])


def test_cycles_reports_groups_and_actual_closed_paths(tmp_path):
    files = {
        "a.py": "from .c import value\n",
        "b.py": "from .a import value\n",
        "c.py": "from .b import value\nfrom .d import value\n",
        "d.py": "from .e import value\n",
        "e.py": "from .d import value\n",
        "entry.py": "from .a import value\n",
    }
    repo = _repo(tmp_path, files)
    raw = _cycles(repo, "--format", "json")
    assert raw.exit_code == 0, raw.output
    assert raw.stderr == ""
    payload = json.loads(raw.stdout)
    assert payload == {"cycles": [
        {"files": ["src/a.py", "src/b.py", "src/c.py"],
         "witness": ["src/a.py", "src/c.py", "src/b.py", "src/a.py"]},
        {"files": ["src/d.py", "src/e.py"], "witness": ["src/d.py", "src/e.py", "src/d.py"]},
    ]}
    assert _cycles(repo, "--format", "json").stdout == raw.stdout

    text = _cycles(repo, "--check")
    assert text.exit_code == 1, text.output
    assert "src/a.py -> src/c.py -> src/b.py -> src/a.py" in text.stdout


def test_cycles_does_not_limit_output_to_the_first_ten_groups(tmp_path):
    files = {}
    for i in range(11):
        files[f"p{i}.py"] = f"from .q{i} import value\n"
        files[f"q{i}.py"] = f"from .p{i} import value\n"
    result = _cycles(_repo(tmp_path, files), "--format", "json")
    assert result.exit_code == 0, result.output
    assert len(json.loads(result.stdout)["cycles"]) == 11


@pytest.mark.parametrize("has_cycle,partial,exit_code", [
    (False, False, 0), (False, True, 2), (True, False, 1), (True, True, 1),
])
def test_cycles_check_distinguishes_a_cycle_from_partial_coverage(tmp_path, has_cycle, partial, exit_code):
    repo = _repo(tmp_path, {
        "a.py": "from .b import value\n",
        "b.py": "from .a import value\n" if has_cycle else "value = 1\n",
    })
    if partial:
        (repo / "src/binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _cycles(repo, "--check", "--format", "json")
    assert result.exit_code == exit_code, result.output
    payload = json.loads(result.stdout)
    assert bool(payload["cycles"]) == has_cycle
    if partial:
        assert "Partial coverage:" in result.stderr
        assert "binary" in payload["partial_coverage"]
    else:
        assert result.stderr == "" and "partial_coverage" not in payload

    if not has_cycle and partial:
        inspection = _cycles(repo)
        assert inspection.exit_code == 0
        assert "scanned import graph" in inspection.stdout
