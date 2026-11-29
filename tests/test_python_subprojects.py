import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.callgraph import build_call_edges
from repowiki.core.dataflow import build_dataflow_edges
from repowiki.core.graph import DependencyGraph
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.testmap import build_test_map

_RUNNER = "packages/runner/src/runner"
_ENTRY = f"{_RUNNER}/entry.py"
_DISPATCH = f"{_RUNNER}/dispatch.py"
_SCORE = "packages/rules/src/rules/scoring.py"
_TEST = "packages/runner/tests/test_dispatch.py"


def _write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    for name in ("runner", "rules"):
        _write(tmp_path, f"packages/{name}/pyproject.toml", f'[project]\nname = "{name}"\nversion = "1.0"\n')
        _write(tmp_path, f"packages/{name}/src/{name}/__init__.py", f'"""{name}"""\n')
    _write(tmp_path, _ENTRY, "from .dispatch import run\n")
    _write(tmp_path, _DISPATCH, "from rules.scoring import score\n\ndef run():\n    return score()\n")
    _write(tmp_path, _SCORE, "def score():\n    return 10\n")
    return tmp_path


def _project(repo):
    return ProjectContext(name="workspace", root=str(repo), files=scan_directory(repo))


def test_trace_continues_from_a_relative_import_into_another_project(repo):
    result = CliRunner().invoke(cli, ["trace", str(repo), _ENTRY, _SCORE, "--format", "json"])
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "source": _ENTRY, "target": _SCORE, "path": [_ENTRY, _DISPATCH, _SCORE], "hops": 2,
    }


def test_impact_counts_importers_in_another_project(repo):
    result = CliRunner().invoke(cli, ["impact", str(repo), _SCORE, "--format", "json"])
    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "file": _SCORE,
        "dependents": [{"path": _DISPATCH, "distance": 1}, {"path": _ENTRY, "distance": 2}],
        "direct": 1, "total": 2,
    }


def test_test_map_names_the_cross_project_test_and_imported_symbol(repo):
    _write(repo, _TEST, "from rules.scoring import score\n\ndef test_score():\n    assert score() == 10\n")
    assert build_test_map(_project(repo)).by_test[_TEST] == {_SCORE: {"score"}}


def test_call_graph_uses_the_import_when_the_bare_name_is_not_unique(repo):
    _write(repo, "standalone.py", "def score():\n    return 20\n")
    assert build_call_edges(_project(repo))[f"{_DISPATCH}:run"] == {f"{_SCORE}:score"}


def test_dataflow_uses_the_explicitly_imported_cross_project_class(repo):
    _write(repo, _DISPATCH, "from rules.scoring import Rule\n\ndef run():\n    return Rule()\n")
    _write(repo, _SCORE, "class Rule:\n    pass\n")
    _write(repo, "standalone.py", "class Rule:\n    pass\n")
    assert build_dataflow_edges(_project(repo)) == {f"{_DISPATCH}:run": {f"{_SCORE}:Rule"}}


def test_package_initializer_is_an_import_target(repo):
    _write(repo, "prepare.py", "import rules\n")
    graph = DependencyGraph.build_from_project(_project(repo)).graph
    assert ("prepare.py", "packages/rules/src/rules/__init__.py") in graph.edges


@pytest.mark.parametrize("existing", ["rules/scoring.py", "src/rules/scoring.py"])
def test_existing_import_root_keeps_precedence(repo, existing):
    _write(repo, existing, "def score():\n    return 30\n")
    graph = DependencyGraph.build_from_project(_project(repo)).graph
    assert list(graph.successors(_DISPATCH)) == [existing]


def test_duplicate_module_names_do_not_select_an_arbitrary_project(repo):
    for project in ("second", "third"):
        _write(repo, f"packages/{project}/pyproject.toml", f'[project]\nname = "{project}"\nversion = "1.0"\n')
        _write(repo, f"packages/{project}/src/rules/scoring.py", "def score():\n    return 20\n")
    graph = DependencyGraph.build_from_project(_project(repo)).graph
    assert not list(graph.successors(_DISPATCH))


def test_ignored_project_marker_does_not_create_an_import_root(repo):
    _write(repo, ".repowikiignore", "packages/rules/pyproject.toml\n")
    graph = DependencyGraph.build_from_project(_project(repo)).graph
    assert _SCORE in graph
    assert not list(graph.successors(_DISPATCH))


def test_missing_relative_module_does_not_fall_back_to_another_project(repo):
    _write(repo, _DISPATCH, "from .rules.scoring import score\n\ndef run():\n    return score()\n")
    _write(repo, _TEST, "from .rules.scoring import score\n")
    _write(repo, "standalone.py", "def score():\n    return 20\n")
    project = _project(repo)
    graph = DependencyGraph.build_from_project(project).graph
    assert not list(graph.successors(_DISPATCH))
    assert not build_test_map(project).by_test[_TEST]
    assert f"{_DISPATCH}:run" not in build_call_edges(project)
