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


def _callpath(root, source, target, fmt="json"):
    return CliRunner().invoke(cli, ["callpath", str(root), source, target, "--format", fmt])


def _callpath_fixture(root):
    (root / "a.py").write_text(
        "from b import middle\nfrom d import middle2\nfrom e import loop\n\n"
        "def start():\n    middle()\n    middle2()\n    loop()\n",
        encoding="utf-8",
    )
    (root / "b.py").write_text("from c import end\n\ndef middle():\n    end()\n", encoding="utf-8")
    (root / "c.py").write_text("def end():\n    pass\n", encoding="utf-8")
    (root / "d.py").write_text("from c import end\n\ndef middle2():\n    end()\n", encoding="utf-8")
    (root / "e.py").write_text("from f import later\n\ndef loop():\n    loop()\n    later()\n", encoding="utf-8")
    (root / "f.py").write_text("from c import end\n\ndef later():\n    end()\n", encoding="utf-8")
    (root / "g.py").write_text("def alone():\n    pass\n", encoding="utf-8")


def test_callpath_returns_one_stable_shortest_static_route(tmp_path):
    _callpath_fixture(tmp_path)

    result = _callpath(tmp_path, "a.py:start", "c.py:end")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "source": "a.py:start", "target": "c.py:end",
        "path": ["a.py:start", "b.py:middle", "c.py:end"], "hops": 2,
    }

    text = _callpath(tmp_path, "start", "end", "text")
    assert text.exit_code == 0
    assert "a.py:start -> b.py:middle -> c.py:end" in text.stdout

    reverse = _callpath(tmp_path, "c.py:end", "a.py:start")
    assert reverse.exit_code == 0
    assert json.loads(reverse.stdout) == {
        "source": "c.py:end", "target": "a.py:start", "path": None, "hops": None,
    }

    alone = _callpath(tmp_path, "g.py:alone", "g.py:alone")
    assert alone.exit_code == 0
    assert json.loads(alone.stdout) == {
        "source": "g.py:alone", "target": "g.py:alone", "path": ["g.py:alone"], "hops": 0,
    }


def test_callpath_names_the_unresolved_end_and_keeps_partial_json_clean(tmp_path):
    _fixture(tmp_path)

    ambiguous = _callpath(tmp_path, "target", "b.py:call_target")
    assert ambiguous.exit_code == 2
    assert not ambiguous.stdout
    assert "Source" in ambiguous.stderr
    assert "a.py:target" in ambiguous.stderr and "c.py:target" in ambiguous.stderr

    missing = _callpath(tmp_path, "a.py:target", "a.py:missing")
    assert missing.exit_code == 2 and not missing.stdout
    assert "Target" in missing.stderr and "not found" in missing.stderr.lower()

    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _callpath(tmp_path, "b.py:call_target", "a.py:target")
    assert result.exit_code == 0, result.output
    assert "Partial coverage:" in result.stderr
    assert "binary" in json.loads(result.stdout)["partial_coverage"]
