"""Offline Python symbol search through the real CLI."""

import json

from click.testing import CliRunner

from repowiki.cli import cli


def _fixture(root):
    (root / "pkg").mkdir()
    (root / "pkg" / "mod.py").write_text(
        """class Parser:
    def parse(self, text: str, *, strict: bool = False) -> dict:
        return {"text": text, "strict": strict}

    async def load(self) -> None:
        return None


async def parse_async(raw: bytes) -> str:
    return raw.decode()


def helper():
    def parse_nested():
        pass
    return parse_nested
""",
        encoding="utf-8",
    )
    (root / "other.py").write_text("def unrelated():\n    pass\n", encoding="utf-8")


def _invoke(root, *args):
    return CliRunner().invoke(cli, ["symbols", str(root), *args])


def test_symbols_searches_names_and_signatures_without_llm(tmp_path):
    _fixture(tmp_path)
    result = _invoke(tmp_path, "parse", "--format", "json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["total"] == 4
    assert payload["count"] == 4
    assert payload["truncated"] is False
    assert [row["name"] for row in payload["symbols"]] == ["load", "parse", "parse_async", "Parser"]
    assert payload["symbols"][3] == {
        "path": "pkg/mod.py",
        "name": "Parser",
        "qualified_name": "Parser",
        "kind": "class",
        "signature": "class Parser",
        "line": 1,
        "end_line": 6,
    }
    method = payload["symbols"][1]
    assert method["qualified_name"] == "Parser.parse"
    assert method["kind"] == "method"
    assert method["signature"] == "def parse(self, text: str, *, strict: bool=False) -> dict"
    assert method["line"] == 2 and method["end_line"] == 3
    async_function = payload["symbols"][2]
    assert async_function["signature"] == "async def parse_async(raw: bytes) -> str"
    assert all("nested" not in row["name"] for row in payload["symbols"])

    text = _invoke(tmp_path, "parse_async", "--format", "text")
    assert text.exit_code == 0
    assert "pkg/mod.py:9" in text.stdout
    assert "async def parse_async(raw: bytes) -> str" in text.stdout


def test_symbols_filters_limits_and_handles_empty_results(tmp_path):
    _fixture(tmp_path)
    classes = _invoke(tmp_path, "parse", "--kind", "class", "--format", "json")
    assert classes.exit_code == 0
    assert json.loads(classes.stdout)["symbols"][0]["kind"] == "class"
    assert json.loads(classes.stdout)["total"] == 1

    limited = _invoke(tmp_path, "parse", "--limit", "2", "--format", "json")
    assert limited.exit_code == 0
    payload = json.loads(limited.stdout)
    assert payload["total"] == 4 and payload["count"] == 2
    assert payload["truncated"] is True

    empty = _invoke(tmp_path, "does-not-exist", "--format", "json")
    assert empty.exit_code == 0
    assert json.loads(empty.stdout)["symbols"] == []
    assert json.loads(empty.stdout)["total"] == 0

    invalid_query = _invoke(tmp_path, " ", "--format", "json")
    assert invalid_query.exit_code == 2 and not invalid_query.stdout
    invalid_limit = _invoke(tmp_path, "parse", "--limit", "0")
    assert invalid_limit.exit_code == 2


def test_symbols_reports_bad_python_and_partial_scan_off_stdout(tmp_path):
    _fixture(tmp_path)
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)

    result = _invoke(tmp_path, "parse_async", "--format", "json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["count"] == 1
    assert payload["symbols"][0]["name"] == "parse_async"
    assert len(payload["errors"]) == 1
    assert payload["errors"][0]["path"] == "broken.py"
    assert "Partial coverage:" in result.stderr
    assert "broken.py" in result.stderr
    assert "binary" in payload["partial_coverage"]
