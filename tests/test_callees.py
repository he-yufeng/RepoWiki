import json

from click.testing import CliRunner

from repowiki.cli import cli


def _write_sources(root, sources):
    for name, source in sources.items():
        (root / name).write_text(source, encoding="utf-8")


def _callees(root, symbol, fmt="json", *args):
    return CliRunner().invoke(cli, ["callees", str(root), symbol, *args, "--format", fmt])


def _transitive_fixture(root):
    _write_sources(root, {
        "t.py": "def target():\n    pass\n",
        "b.py": "from t import target\n\ndef beta():\n    target()\n",
        "z.py": "from t import target\n\ndef zeta():\n    target()\n",
        "m.py": (
            "from b import beta\n"
            "from z import zeta\n\n"
            "def mid():\n"
            "    beta()\n"
            "    zeta()\n"
        ),
        "a.py": "from m import mid\n\ndef alpha():\n    mid()\n",
    })


def test_callees_direct_reports_forward_calls_and_empty_results(tmp_path):
    _write_sources(tmp_path, {
        "a.py": "def target():\n    pass\n",
        "b.py": "from a import target\n\ndef call_target():\n    target()\n",
        "c.py": "def target():\n    pass\n",
    })

    result = _callees(tmp_path, "b.py:call_target")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "symbol": "b.py:call_target", "callees": ["a.py:target"],
    }
    text = _callees(tmp_path, "b.py:call_target", "text")
    assert text.exit_code == 0 and "a.py:target" in text.stdout

    empty = _callees(tmp_path, "a.py:target")
    assert empty.exit_code == 0 and json.loads(empty.stdout)["callees"] == []
    assert _callees(tmp_path, "target").exit_code == 2
    assert _callees(tmp_path, "a.py:missing").exit_code == 2


def test_callees_transitive_lists_forward_chains_nearest_first(tmp_path):
    _transitive_fixture(tmp_path)

    result = _callees(tmp_path, "m.py:mid", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "symbol": "m.py:mid",
        "callees": [
            {"callee": "b.py:beta", "hops": 1, "path": ["m.py:mid", "b.py:beta"]},
            {"callee": "z.py:zeta", "hops": 1, "path": ["m.py:mid", "z.py:zeta"]},
            {
                "callee": "t.py:target", "hops": 2,
                "path": ["m.py:mid", "b.py:beta", "t.py:target"],
            },
        ],
    }

    text = _callees(tmp_path, "m.py:mid", "text", "--transitive")
    assert text.exit_code == 0, text.output
    assert text.stdout == (
        "Transitive static callees of m.py:mid (nearest first):\n"
        "  1  b.py:beta\n"
        "     m.py:mid -> b.py:beta\n"
        "  1  z.py:zeta\n"
        "     m.py:mid -> z.py:zeta\n"
        "  2  t.py:target\n"
        "     m.py:mid -> b.py:beta -> t.py:target\n"
    )


def test_callees_transitive_equal_length_forks_choose_smallest_next_hop(tmp_path):
    _write_sources(tmp_path, {
        "t.py": "def target():\n    pass\n",
        "left.py": "from t import target\n\ndef left():\n    target()\n",
        "right.py": "from t import target\n\ndef right():\n    target()\n",
        "top.py": (
            "from left import left\n"
            "from right import right\n\n"
            "def top():\n"
            "    left()\n"
            "    right()\n"
        ),
    })

    first = _callees(tmp_path, "top.py:top", "json", "--transitive")
    assert first.exit_code == 0, first.output
    assert json.loads(first.stdout) == {
        "symbol": "top.py:top",
        "callees": [
            {"callee": "left.py:left", "hops": 1, "path": ["top.py:top", "left.py:left"]},
            {"callee": "right.py:right", "hops": 1, "path": ["top.py:top", "right.py:right"]},
            {
                "callee": "t.py:target", "hops": 2,
                "path": ["top.py:top", "left.py:left", "t.py:target"],
            },
        ],
    }
    assert _callees(tmp_path, "top.py:top", "json", "--transitive").stdout == first.stdout


def test_callees_transitive_handles_cycles_without_listing_the_symbol(tmp_path):
    _write_sources(tmp_path, {
        "a.py": "from b import beta\n\ndef target():\n    beta()\n",
        "b.py": "from c import gamma\n\ndef beta():\n    gamma()\n",
        "c.py": "from a import target\n\ndef gamma():\n    target()\n",
    })

    result = _callees(tmp_path, "a.py:target", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "symbol": "a.py:target",
        "callees": [
            {"callee": "b.py:beta", "hops": 1, "path": ["a.py:target", "b.py:beta"]},
            {"callee": "c.py:gamma", "hops": 2, "path": ["a.py:target", "b.py:beta", "c.py:gamma"]},
        ],
    }


def test_callees_transitive_depth_bounds_and_requires_flag(tmp_path):
    _transitive_fixture(tmp_path)

    one = _callees(tmp_path, "m.py:mid", "json", "--transitive", "--depth", "1")
    assert json.loads(one.stdout)["callees"] == [
        {"callee": "b.py:beta", "hops": 1, "path": ["m.py:mid", "b.py:beta"]},
        {"callee": "z.py:zeta", "hops": 1, "path": ["m.py:mid", "z.py:zeta"]},
    ]
    two = _callees(tmp_path, "m.py:mid", "json", "--transitive", "--depth", "2")
    assert [entry["callee"] for entry in json.loads(two.stdout)["callees"]] == [
        "b.py:beta", "z.py:zeta", "t.py:target",
    ]
    missing = _callees(tmp_path, "m.py:mid", "text", "--depth", "1")
    assert missing.exit_code == 2 and "--depth requires --transitive" in missing.stderr


def test_callees_keeps_partial_scan_warning_off_json_stdout(tmp_path):
    _write_sources(tmp_path, {"a.py": "def target():\n    pass\n", "b.py": "from a import target\n\ndef call():\n    target()\n"})
    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)

    result = _callees(tmp_path, "b.py:call", "json", "--transitive")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["callees"] == [
        {"callee": "a.py:target", "hops": 1, "path": ["b.py:call", "a.py:target"]},
    ]
    assert "binary" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr
