import json

from click.testing import CliRunner

from repowiki.cli import cli


def _write(repo, name, content):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def test_testmap_json_lists_reach_counts_and_gaps(tmp_path):
    _write(tmp_path, "core.py", "def answer():\n    return 42\n")
    _write(tmp_path, "orphan.py", "value = 1\n")
    _write(
        tmp_path,
        "tests/test_core.py",
        "from core import answer\n\ndef test_answer():\n    assert answer() == 42\n",
    )
    _write(tmp_path, "tests/test_empty.py", "def test_nothing():\n    assert True\n")
    runner = CliRunner()

    result = runner.invoke(cli, ["testmap", str(tmp_path), "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["root"] == str(tmp_path)
    assert payload["sources"] == [
        {
            "path": "core.py",
            "tests": [{"path": "tests/test_core.py", "symbols": ["answer"]}],
        }
    ]
    assert payload["untested_sources"] == ["orphan.py"]
    assert payload["unreferencing_tests"] == ["tests/test_empty.py"]
    assert payload["counts"] == {
        "test_files": 2,
        "reached_sources": 1,
        "untested_sources": 1,
        "unreferencing_tests": 1,
    }
    assert "partial_coverage" not in payload


def test_testmap_text_names_symbols_and_gap_semantics(tmp_path):
    _write(tmp_path, "core.py", "def answer():\n    return 42\n")
    _write(tmp_path, "orphan.py", "value = 1\n")
    _write(tmp_path, "tests/test_core.py", "from core import answer\n")
    runner = CliRunner()

    result = runner.invoke(cli, ["testmap", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "core.py" in result.stdout
    assert "tests/test_core.py" in result.stdout
    assert "answer" in result.stdout
    assert "No test imports" in result.stdout
    assert "not a coverage claim" in result.stdout


def test_testmap_check_distinguishes_clean_gaps_and_partial(tmp_path):
    _write(tmp_path, "core.py", "def answer():\n    return 42\n")
    _write(tmp_path, "tests/test_core.py", "from core import answer\n")
    runner = CliRunner()
    command = ["testmap", str(tmp_path), "--check", "--format", "json"]

    clean = runner.invoke(cli, command)
    assert clean.exit_code == 0, clean.output
    assert json.loads(clean.stdout)["counts"]["untested_sources"] == 0

    _write(tmp_path, "orphan.py", "value = 1\n")
    gaps = runner.invoke(cli, command)
    assert gaps.exit_code == 1, gaps.output
    assert json.loads(gaps.stdout)["untested_sources"] == ["orphan.py"]

    (tmp_path / "orphan.py").unlink()
    _write(tmp_path, "binary.py", b"\x00\x7f\x01" * 16)
    partial = runner.invoke(cli, command)
    assert partial.exit_code == 2, partial.output
    assert "1 binary" in json.loads(partial.stdout)["partial_coverage"]
    assert "Partial coverage:" in partial.stderr


def test_testmap_json_is_byte_stable(tmp_path):
    _write(tmp_path, "core.py", "def answer():\n    return 42\n")
    _write(tmp_path, "tests/test_a.py", "from core import answer\n")
    _write(tmp_path, "tests/test_b.py", "import core\n")
    runner = CliRunner()
    command = ["testmap", str(tmp_path), "--format", "json"]

    first = runner.invoke(cli, command)
    second = runner.invoke(cli, command)

    assert first.exit_code == second.exit_code == 0
    assert first.stdout == second.stdout
    assert json.loads(first.stdout)["sources"][0]["tests"] == [
        {"path": "tests/test_a.py", "symbols": ["answer"]},
        {"path": "tests/test_b.py", "symbols": []},
    ]
