"""Deterministic whole-graph export through the public CLI."""

import json

from click.testing import CliRunner

from repowiki.cli import cli


def test_graph_exports_nodes_edges_and_isolated_files_deterministically(tmp_path):
    (tmp_path / "a.py").write_text("from b import value\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "isolated.py").write_text("# no imports\n", encoding="utf-8")
    runner = CliRunner()

    first = runner.invoke(cli, ["graph", str(tmp_path), "--format", "json"])
    second = runner.invoke(cli, ["graph", str(tmp_path), "--format", "json"])

    assert first.exit_code == second.exit_code == 0, first.output + first.stderr
    assert first.output == second.output
    payload = json.loads(first.output)
    assert payload == {
        "root": str(tmp_path),
        "files": [
            {"path": "a.py", "language": "python", "lines": 2},
            {"path": "b.py", "language": "python", "lines": 2},
            {"path": "isolated.py", "language": "python", "lines": 2},
        ],
        "edges": [{"importer": "a.py", "dependency": "b.py"}],
    }

    text = runner.invoke(cli, ["graph", str(tmp_path)])
    assert text.exit_code == 0
    assert "3 files, 1 resolved import edge" in text.output
    assert "a.py -> b.py" in text.output


def test_graph_marks_partial_coverage_without_failing_the_view(tmp_path):
    (tmp_path / "a.py").write_text("from b import value\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)

    result = CliRunner().invoke(cli, ["graph", str(tmp_path), "--format", "json"])

    assert result.exit_code == 0, result.output + result.stderr
    payload = json.loads(result.stdout)
    assert "binary" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr
    assert payload["edges"] == [{"importer": "a.py", "dependency": "b.py"}]
