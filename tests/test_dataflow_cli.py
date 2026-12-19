import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.dataflow import build_dataflow_edges
from repowiki.core.models import FileInfo, ProjectContext


def _dataflow(root, fmt="json"):
    return CliRunner().invoke(cli, ["dataflow", str(root), "--format", fmt])


def test_dataflow_reports_class_producers_and_consumers(tmp_path):
    (tmp_path / "models.py").write_text(
        "class Config:\n    pass\n\nclass Token:\n    pass\n", encoding="utf-8"
    )
    (tmp_path / "app.py").write_text(
        "from models import Config, Token\n\n"
        "def load() -> Config:\n"
        "    return Config()\n\n"
        "def run(cfg: Config) -> Token:\n"
        "    return Token()\n",
        encoding="utf-8",
    )
    (tmp_path / "orphan.py").write_text(
        "class Orphan:\n    pass\n", encoding="utf-8"
    )

    result = _dataflow(tmp_path)
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "root": str(tmp_path),
        "classes": [
            {
                "class": "models.py:Config",
                "producers": ["app.py:load"],
                "consumers": ["app.py:run"],
            },
            {
                "class": "models.py:Token",
                "producers": ["app.py:run"],
                "consumers": [],
            },
        ],
    }

    text = _dataflow(tmp_path, "text")
    assert text.exit_code == 0 and not text.stderr
    assert text.stdout == (
        "Data flow through project classes (producers create; consumers receive):\n"
        "  models.py:Config\n"
        "    producers: app.py:load\n"
        "    consumers: app.py:run\n"
        "  models.py:Token\n"
        "    producers: app.py:run\n"
    )


def test_dataflow_empty_graph_and_partial_coverage(tmp_path):
    (tmp_path / "app.py").write_text("def main():\n    pass\n", encoding="utf-8")
    empty = _dataflow(tmp_path)
    assert empty.exit_code == 0 and not empty.stderr
    assert json.loads(empty.stdout) == {"root": str(tmp_path), "classes": []}
    empty_text = _dataflow(tmp_path, "text")
    assert empty_text.exit_code == 0
    assert "No static data-flow edges" in empty_text.stdout

    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    partial = _dataflow(tmp_path)
    assert partial.exit_code == 0, partial.output
    assert "Partial coverage:" in partial.stderr
    payload = json.loads(partial.stdout)
    assert payload["classes"] == [] and "binary" in payload["partial_coverage"]


def test_dataflow_cli_is_not_truncated_by_the_mermaid_budget(tmp_path):
    lines = [f"class C{index:03d}:\n    pass\n\n" for index in range(130)]
    for index in range(130):
        lines.append(
            f"def make_{index:03d}() -> C{index:03d}:\n"
            f"    return C{index:03d}()\n\n"
            f"def use_{index:03d}(value: C{index:03d}) -> None:\n"
            "    pass\n\n"
        )
    source = "".join(lines)
    (tmp_path / "flow.py").write_text(source, encoding="utf-8")
    project = ProjectContext(
        name="demo",
        root=str(tmp_path),
        files=[
            FileInfo(
                path="flow.py", size=len(source), language="python", content=source
            )
        ],
    )

    capped = build_dataflow_edges(project)
    complete = build_dataflow_edges(project, cap=False)

    assert "flow.py:C129" not in capped
    assert complete["flow.py:make_129"] == {"flow.py:C129"}
    assert complete["flow.py:C129"] == {"flow.py:use_129"}

    result = _dataflow(tmp_path)
    assert result.exit_code == 0 and not result.stderr
    payload = json.loads(result.stdout)
    assert len(payload["classes"]) == 130
    assert payload["classes"][-1] == {
        "class": "flow.py:C129",
        "producers": ["flow.py:make_129"],
        "consumers": ["flow.py:use_129"],
    }
