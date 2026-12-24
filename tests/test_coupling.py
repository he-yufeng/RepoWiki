"""Exercise module coupling reports against real local import graphs."""

import json

from click.testing import CliRunner

from repowiki.cli import cli


def _repo(tmp_path, files):
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp_path


def _coupling(repo, *args):
    return CliRunner().invoke(cli, ["coupling", str(repo), *args])


def _make_repo(tmp_path):
    # api imports core (two files each: one edge) and web imports api and core.
    return _repo(
        tmp_path,
        {
            "api/handler.py": "from core.engine import run\n",
            "api/routes.py": "from core.store import save\n",
            "core/engine.py": "from core.store import save\n",
            "core/store.py": "def save(): ...\n",
            "web/app.py": "from api.handler import run\nfrom core.store import save\n",
            "web/view.py": "def render(): ...\n",
            "notes.py": "# top-level file lands in root\n",
        },
    )


def test_coupling_reports_pairs_once_and_ignores_internal_edges(tmp_path):
    repo = _make_repo(tmp_path)
    raw = _coupling(repo, "--format", "json")
    assert raw.exit_code == 0, raw.output
    assert raw.stderr == ""
    payload = json.loads(raw.stdout)
    assert payload == {
        "root": str(repo),
        "counts": {"modules": 4, "files": 7, "inter_module_edges": 3},
        "modules": [
            {
                "module": "web", "files": 2, "afferent": 0, "efferent": 2, "instability": 1.0,
                "imports": ["api", "core"], "imported_by": [],
            },
            {
                "module": "api", "files": 2, "afferent": 1, "efferent": 1, "instability": 0.5,
                "imports": ["core"], "imported_by": ["web"],
            },
            {
                "module": "core", "files": 2, "afferent": 2, "efferent": 0, "instability": 0.0,
                "imports": [], "imported_by": ["api", "web"],
            },
            {
                "module": "root", "files": 1, "afferent": 0, "efferent": 0, "instability": 0.0,
                "imports": [], "imported_by": [],
            },
        ],
    }
    assert _coupling(repo, "--format", "json").stdout == raw.stdout


def test_coupling_sorts_most_unstable_first_and_text_has_counts(tmp_path):
    repo = _make_repo(tmp_path)
    result = _coupling(repo)
    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert "4 module(s), 7 file(s), 3 inter-module edge(s)" in lines[0]
    order = [line.split()[0] for line in lines[1:]]
    assert order == ["web", "api", "core", "root"]
    web = lines[1]
    assert "files=   2" in web and "Ca=  0" in web and "Ce=  2" in web
    assert "instability=1.0000" in web


def test_coupling_src_layout_uses_child_package_and_single_file_repo(tmp_path):
    src_repo = _repo(
        tmp_path / "src_repo",
        {
            "src/pkg_a/one.py": "from pkg_b.two import value\n",
            "src/pkg_b/two.py": "value = 1\n",
        },
    )
    payload = json.loads(_coupling(src_repo, "--format", "json").stdout)
    modules = {entry["module"]: entry for entry in payload["modules"]}
    assert set(modules) == {"pkg_a", "pkg_b"}
    assert modules["pkg_a"]["efferent"] == 1 and modules["pkg_a"]["afferent"] == 0
    assert modules["pkg_b"]["afferent"] == 1 and modules["pkg_b"]["efferent"] == 0
    assert modules["pkg_a"]["imports"] == ["pkg_b"] and modules["pkg_a"]["imported_by"] == []
    assert modules["pkg_b"]["imports"] == [] and modules["pkg_b"]["imported_by"] == ["pkg_a"]

    lonely = _repo(tmp_path / "lonely", {"only.py": "x = 1\n"})
    body = json.loads(_coupling(lonely, "--format", "json").stdout)
    assert body["counts"] == {"modules": 1, "files": 1, "inter_module_edges": 0}
    assert body["modules"] == [
        {
            "module": "root", "files": 1, "afferent": 0, "efferent": 0, "instability": 0.0,
            "imports": [], "imported_by": [],
        }
    ]


def test_coupling_reports_partial_coverage_on_stderr_and_json(tmp_path):
    repo = _make_repo(tmp_path)
    (repo / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _coupling(repo, "--format", "json")
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert "Partial coverage:" in result.stderr
    assert "binary" in payload["partial_coverage"]
    assert payload["counts"]["files"] == 7
