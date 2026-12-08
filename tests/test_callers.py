import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.callgraph import build_call_edges
from repowiki.core.models import FileInfo, ProjectContext


def _fixture(root):
    (root / "a.py").write_text("def target():\n    pass\n", encoding="utf-8")
    (root / "b.py").write_text(
        "from a import target\n\ndef call_target():\n    target()\n",
        encoding="utf-8",
    )
    (root / "c.py").write_text("def target():\n    pass\n", encoding="utf-8")


def _callers(root, symbol, fmt="json"):
    return CliRunner().invoke(cli, ["callers", str(root), symbol, "--format", fmt])


def test_callers_reports_direct_static_callers_without_guessing_bare_names(tmp_path):
    _fixture(tmp_path)

    result = _callers(tmp_path, "a.py:target")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "symbol": "a.py:target",
        "callers": ["b.py:call_target"],
    }

    text = _callers(tmp_path, "a.py:target", "text")
    assert text.exit_code == 0 and "b.py:call_target" in text.stdout
    empty = _callers(tmp_path, "b.py:call_target")
    assert empty.exit_code == 0 and json.loads(empty.stdout)["callers"] == []

    ambiguous = _callers(tmp_path, "target")
    assert ambiguous.exit_code == 2
    assert not ambiguous.stdout
    assert "a.py:target" in ambiguous.stderr and "c.py:target" in ambiguous.stderr


def test_callers_rejects_unknown_symbols_and_keeps_partial_json_clean(tmp_path):
    _fixture(tmp_path)
    missing = _callers(tmp_path, "a.py:missing")
    assert missing.exit_code == 2 and not missing.stdout
    assert "not found" in missing.stderr.lower()

    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _callers(tmp_path, "a.py:target")
    assert result.exit_code == 0, result.output
    assert "Partial coverage:" in result.stderr
    assert "binary" in json.loads(result.stdout)["partial_coverage"]


def test_query_graph_is_not_truncated_by_the_mermaid_budget(tmp_path):
    sources = {"a.py": "def target():\n    pass\n"}
    sources["b.py"] = "from a import target\n\n" + "\n".join(
        f"def caller_{index}():\n    target()\n" for index in range(130)
    )
    project = ProjectContext(
        name="demo",
        root=str(tmp_path),
        files=[
            FileInfo(path=path, size=len(src), language="python", content=src)
            for path, src in sources.items()
        ],
    )

    capped = build_call_edges(project)
    complete = build_call_edges(project, cap=False)

    assert "b.py:caller_129" not in capped
    assert complete["b.py:caller_129"] == {"a.py:target"}
    assert len(complete) == 130
