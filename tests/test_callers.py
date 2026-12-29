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


def _callers(root, symbol, fmt="json", *args):
    return CliRunner().invoke(cli, ["callers", str(root), symbol, *args, "--format", fmt])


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


def _write_sources(root, sources):
    for path, source in sources.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")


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


def test_callers_transitive_lists_reachable_callers_nearest_first_with_witnesses(tmp_path):
    _transitive_fixture(tmp_path)

    result = _callers(tmp_path, "t.py:target", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "symbol": "t.py:target",
        "callers": [
            {"caller": "b.py:beta", "hops": 1, "path": ["b.py:beta", "t.py:target"]},
            {"caller": "z.py:zeta", "hops": 1, "path": ["z.py:zeta", "t.py:target"]},
            {
                "caller": "m.py:mid", "hops": 2,
                "path": ["m.py:mid", "b.py:beta", "t.py:target"],
            },
            {
                "caller": "a.py:alpha", "hops": 3,
                "path": ["a.py:alpha", "m.py:mid", "b.py:beta", "t.py:target"],
            },
        ],
    }

    text = _callers(tmp_path, "t.py:target", "text", "--transitive")
    assert text.exit_code == 0, text.output
    assert text.stdout == (
        "Transitive static callers of t.py:target (nearest first):\n"
        "  1  b.py:beta\n"
        "     b.py:beta -> t.py:target\n"
        "  1  z.py:zeta\n"
        "     z.py:zeta -> t.py:target\n"
        "  2  m.py:mid\n"
        "     m.py:mid -> b.py:beta -> t.py:target\n"
        "  3  a.py:alpha\n"
        "     a.py:alpha -> m.py:mid -> b.py:beta -> t.py:target\n"
    )


def test_callers_transitive_breaks_equal_length_forks_by_smallest_next_hop(tmp_path):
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

    first = _callers(tmp_path, "t.py:target", "json", "--transitive")
    assert first.exit_code == 0, first.output
    assert not first.stderr
    assert json.loads(first.stdout) == {
        "symbol": "t.py:target",
        "callers": [
            {"caller": "left.py:left", "hops": 1, "path": ["left.py:left", "t.py:target"]},
            {"caller": "right.py:right", "hops": 1, "path": ["right.py:right", "t.py:target"]},
            {
                "caller": "top.py:top", "hops": 2,
                "path": ["top.py:top", "left.py:left", "t.py:target"],
            },
        ],
    }
    assert _callers(tmp_path, "t.py:target", "json", "--transitive").stdout == first.stdout


def test_callers_transitive_takes_shortest_route_over_earlier_longer_branch(tmp_path):
    _write_sources(tmp_path, {
        "t.py": "def target():\n    pass\n",
        "a_long.py": "from t import target\n\ndef long_hop():\n    target()\n",
        "b_mid.py": "from a_long import long_hop\n\ndef mid():\n    long_hop()\n",
        "c_short.py": "from t import target\n\ndef short_hop():\n    target()\n",
        "entry.py": (
            "from b_mid import mid\n"
            "from c_short import short_hop\n\n"
            "def entry():\n"
            "    mid()\n"
            "    short_hop()\n"
        ),
    })

    result = _callers(tmp_path, "t.py:target", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["callers"] == [
        {"caller": "a_long.py:long_hop", "hops": 1, "path": ["a_long.py:long_hop", "t.py:target"]},
        {"caller": "c_short.py:short_hop", "hops": 1, "path": ["c_short.py:short_hop", "t.py:target"]},
        {
            "caller": "b_mid.py:mid", "hops": 2,
            "path": ["b_mid.py:mid", "a_long.py:long_hop", "t.py:target"],
        },
        {
            "caller": "entry.py:entry", "hops": 2,
            "path": ["entry.py:entry", "c_short.py:short_hop", "t.py:target"],
        },
    ]


def test_callers_transitive_handles_cycles_without_looping_or_listing_the_symbol(tmp_path):
    _write_sources(tmp_path, {
        "t.py": (
            "from b import b\n\n"
            "def target():\n"
            "    target()\n"
            "    b()\n"
        ),
        "a.py": (
            "from t import target\n"
            "from b import b\n\n"
            "def a():\n"
            "    target()\n"
            "    b()\n"
        ),
        "b.py": "from a import a\n\ndef b():\n    a()\n",
    })

    direct = _callers(tmp_path, "t.py:target", "json")
    assert direct.exit_code == 0, direct.output
    assert json.loads(direct.stdout) == {"symbol": "t.py:target", "callers": ["a.py:a"]}

    result = _callers(tmp_path, "t.py:target", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "symbol": "t.py:target",
        "callers": [
            {"caller": "a.py:a", "hops": 1, "path": ["a.py:a", "t.py:target"]},
            {"caller": "b.py:b", "hops": 2, "path": ["b.py:b", "a.py:a", "t.py:target"]},
        ],
    }


def test_callers_transitive_keeps_symbol_resolution_ambiguity_and_empty_results(tmp_path):
    _fixture(tmp_path)

    ambiguous = _callers(tmp_path, "target", "json", "--transitive")
    assert ambiguous.exit_code == 2
    assert not ambiguous.stdout
    assert "ambiguous" in ambiguous.stderr.lower()
    assert "a.py:target" in ambiguous.stderr and "c.py:target" in ambiguous.stderr

    qualified = _callers(tmp_path, "a.py:target", "json", "--transitive")
    assert qualified.exit_code == 0, qualified.output
    assert json.loads(qualified.stdout) == {
        "symbol": "a.py:target",
        "callers": [
            {"caller": "b.py:call_target", "hops": 1, "path": ["b.py:call_target", "a.py:target"]},
        ],
    }

    empty = _callers(tmp_path, "c.py:target", "json", "--transitive")
    assert empty.exit_code == 0, empty.output
    assert not empty.stderr
    assert json.loads(empty.stdout) == {"symbol": "c.py:target", "callers": []}

    empty_text = _callers(tmp_path, "c.py:target", "text", "--transitive")
    assert empty_text.exit_code == 0, empty_text.output
    assert empty_text.stdout == (
        "No static callers for c.py:target in the scanned Python call graph.\n"
    )

    missing = _callers(tmp_path, "c.py:missing", "json", "--transitive")
    assert missing.exit_code == 2 and not missing.stdout
    assert "not found" in missing.stderr.lower()


def test_callers_transitive_depth_bounds_reach_and_requires_the_flag(tmp_path):
    _write_sources(tmp_path, {
        "t.py": "def target():\n    pass\n",
        "one.py": "from t import target\n\ndef one():\n    target()\n",
        "two.py": "from one import one\n\ndef two():\n    one()\n",
        "three.py": "from two import two\n\ndef three():\n    two()\n",
    })

    everything = _callers(tmp_path, "t.py:target", "json", "--transitive")
    assert everything.exit_code == 0, everything.output
    assert [entry["caller"] for entry in json.loads(everything.stdout)["callers"]] == [
        "one.py:one", "two.py:two", "three.py:three",
    ]

    one_hop = _callers(tmp_path, "t.py:target", "json", "--transitive", "--depth", "1")
    assert one_hop.exit_code == 0, one_hop.output
    assert json.loads(one_hop.stdout)["callers"] == [
        {"caller": "one.py:one", "hops": 1, "path": ["one.py:one", "t.py:target"]},
    ]

    two_hops = _callers(tmp_path, "t.py:target", "json", "--transitive", "--depth", "2")
    assert two_hops.exit_code == 0, two_hops.output
    assert [entry["caller"] for entry in json.loads(two_hops.stdout)["callers"]] == [
        "one.py:one", "two.py:two",
    ]

    text = _callers(tmp_path, "t.py:target", "text", "--transitive", "--depth", "1")
    assert text.exit_code == 0, text.output
    assert text.stdout == (
        "Transitive static callers of t.py:target within 1 hop(s) (nearest first):\n"
        "  1  one.py:one\n"
        "     one.py:one -> t.py:target\n"
    )

    zero = _callers(tmp_path, "t.py:target", "text", "--transitive", "--depth", "0")
    assert zero.exit_code == 2 and not zero.stdout
    assert "Invalid value for '--depth'" in zero.stderr

    missing_flag = _callers(tmp_path, "t.py:target", "text", "--depth", "1")
    assert missing_flag.exit_code == 2 and not missing_flag.stdout
    assert "--depth requires --transitive" in missing_flag.stderr


def test_callers_transitive_keeps_partial_scan_warning_off_json_stdout(tmp_path):
    _fixture(tmp_path)
    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)

    result = _callers(tmp_path, "a.py:target", "json", "--transitive")
    assert result.exit_code == 0, result.output
    assert "Partial coverage:" in result.stderr
    payload = json.loads(result.stdout)
    assert payload["callers"] == [
        {"caller": "b.py:call_target", "hops": 1, "path": ["b.py:call_target", "a.py:target"]},
    ]
    assert "binary" in payload["partial_coverage"]


def test_callers_transitive_reuses_method_name_resolution(tmp_path):
    _write_sources(tmp_path, {
        "svc.py": (
            "class Engine:\n"
            "    def start(self):\n"
            "        self.run()\n\n"
            "    def run(self):\n"
            "        self.boot()\n\n"
            "    def boot(self):\n"
            "        pass\n"
        ),
    })

    qualified = _callers(tmp_path, "svc.py:Engine.boot", "json", "--transitive")
    assert qualified.exit_code == 0, qualified.output
    expected = [
        {"caller": "svc.py:Engine.run", "hops": 1, "path": ["svc.py:Engine.run", "svc.py:Engine.boot"]},
        {
            "caller": "svc.py:Engine.start", "hops": 2,
            "path": ["svc.py:Engine.start", "svc.py:Engine.run", "svc.py:Engine.boot"],
        },
    ]
    assert json.loads(qualified.stdout) == {"symbol": "svc.py:Engine.boot", "callers": expected}

    bare = _callers(tmp_path, "boot", "json", "--transitive")
    assert bare.exit_code == 0, bare.output
    assert json.loads(bare.stdout) == {"symbol": "svc.py:Engine.boot", "callers": expected}


def test_callers_default_direct_text_and_json_are_unchanged(tmp_path):
    _transitive_fixture(tmp_path)

    as_json = _callers(tmp_path, "t.py:target")
    assert as_json.exit_code == 0, as_json.output
    assert not as_json.stderr
    assert as_json.stdout == '{"symbol": "t.py:target", "callers": ["b.py:beta", "z.py:zeta"]}\n'

    as_text = _callers(tmp_path, "t.py:target", "text")
    assert as_text.exit_code == 0, as_text.output
    assert as_text.stdout == (
        "Direct static callers of t.py:target:\n"
        "  b.py:beta\n"
        "  z.py:zeta\n"
    )

    empty_json = _callers(tmp_path, "a.py:alpha")
    assert empty_json.exit_code == 0, empty_json.output
    assert empty_json.stdout == '{"symbol": "a.py:alpha", "callers": []}\n'

    empty_text = _callers(tmp_path, "a.py:alpha", "text")
    assert empty_text.exit_code == 0, empty_text.output
    assert empty_text.stdout == (
        "No static callers for a.py:alpha in the scanned Python call graph.\n"
    )


def test_callers_resolve_imported_class_methods_and_module_functions(tmp_path):
    sources = {
        "worker.py": (
            "def helper():\n"
            "    pass\n\n"
            "class Worker:\n"
            "    def run(self):\n"
            "        helper()\n"
        ),
        "other.py": (
            "from worker import Worker as W\n"
            "from worker import helper as h\n"
            "import worker as mod\n\n"
            "def via_class():\n"
            "    W.run()\n\n"
            "def via_alias():\n"
            "    h()\n\n"
            "def via_module():\n"
            "    mod.helper()\n"
        ),
        "negative.py": (
            "from worker import Worker\n"
            "import worker as mod\n\n"
            "def instance_call():\n"
            "    Worker().run()\n\n"
            "def missing_member():\n"
            "    Worker.missing()\n\n"
            "def missing_module_member():\n"
            "    mod.missing()\n\n"
            "def runtime_value(x):\n"
            "    x.run()\n"
        ),
    }
    _write_sources(tmp_path, sources)
    project = ProjectContext(
        name="demo",
        root=str(tmp_path),
        files=[
            FileInfo(path=path, size=len(src), language="python", content=src)
            for path, src in sources.items()
        ],
    )

    edges = build_call_edges(project, cap=False)
    assert edges == {
        "worker.py:Worker.run": {"worker.py:helper"},
        "other.py:via_class": {"worker.py:Worker.run"},
        "other.py:via_alias": {"worker.py:helper"},
        "other.py:via_module": {"worker.py:helper"},
    }

    direct = _callers(tmp_path, "worker.py:Worker.run")
    assert direct.exit_code == 0, direct.output
    assert json.loads(direct.stdout) == {
        "symbol": "worker.py:Worker.run",
        "callers": ["other.py:via_class"],
    }

    helper = _callers(tmp_path, "worker.py:helper")
    assert helper.exit_code == 0, helper.output
    assert json.loads(helper.stdout) == {
        "symbol": "worker.py:helper",
        "callers": ["other.py:via_alias", "other.py:via_module", "worker.py:Worker.run"],
    }

    route = _callpath(tmp_path, "other.py:via_class", "worker.py:helper")
    assert route.exit_code == 0, route.output
    assert json.loads(route.stdout) == {
        "source": "other.py:via_class",
        "target": "worker.py:helper",
        "path": ["other.py:via_class", "worker.py:Worker.run", "worker.py:helper"],
        "hops": 2,
    }
