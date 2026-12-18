"""affected-tests command: static test selection for changed paths."""

import json
import subprocess

import pytest
from click.testing import CliRunner

from repowiki.cli import cli


def _repo(tmp_path):
    root = tmp_path / "repo"
    files = {
        "src/pkg/__init__.py": "",
        "src/pkg/leaf.py": "value = 1\n",
        "src/pkg/mid.py": "from .leaf import value\n",
        "src/pkg/helper.py": "from .mid import value\n",
        "src/pkg/test_direct.py": "from .leaf import value\n",
        "src/pkg/test_mid.py": "from .mid import value\n",
        "src/pkg/test_via_helper.py": "from .helper import value\n",
        "src/pkg/isolated.py": "value = 2\n",
        "web/src/store.ts": "export const store = {};\n",
        "web/src/store.test.ts": "import { store } from './store';\n",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _affected(root, *args):
    return CliRunner().invoke(cli, ["affected-tests", str(root), *args])


def test_affected_tests_json_maps_changed_source_to_sorted_test_files(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/leaf.py", "--format", "json")

    assert result.exit_code == 0, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "root": str(root),
        "changed": [{
            "path": "src/pkg/leaf.py",
            "change": "M",
            "tests": [
                {"path": "src/pkg/test_direct.py", "hops": 1},
                {"path": "src/pkg/test_mid.py", "hops": 2},
                {"path": "src/pkg/test_via_helper.py", "hops": 3},
            ],
        }],
        "tests": [
            "src/pkg/test_direct.py",
            "src/pkg/test_mid.py",
            "src/pkg/test_via_helper.py",
        ],
        "unindexed": [],
    }


def test_affected_tests_depth_limits_import_distance(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/mid.py", "--depth", "1", "--format", "json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["changed"] == [{
        "path": "src/pkg/mid.py",
        "change": "M",
        "tests": [{"path": "src/pkg/test_mid.py", "hops": 1}],
    }]
    assert json.loads(result.stdout)["tests"] == ["src/pkg/test_mid.py"]


def test_affected_tests_changed_test_file_includes_itself(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/test_direct.py", "--format", "json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["changed"] == [{
        "path": "src/pkg/test_direct.py",
        "change": "M",
        "tests": [{"path": "src/pkg/test_direct.py", "hops": 0}],
    }]


def test_affected_tests_handles_javascript_tests_and_unindexed_paths(tmp_path):
    root = _repo(tmp_path)
    result = _affected(
        root, "web/src/store.ts", "src/pkg/missing.py", "--format", "json"
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["changed"] == [{
        "path": "web/src/store.ts",
        "change": "M",
        "tests": [{"path": "web/src/store.test.ts", "hops": 1}],
    }]
    assert payload["tests"] == ["web/src/store.test.ts"]
    assert payload["unindexed"] == ["src/pkg/missing.py"]


def test_affected_tests_normalizes_and_dedupes_file_arguments(tmp_path):
    root = _repo(tmp_path)
    result = _affected(
        root, r".\src\pkg\leaf.py", "src/pkg/leaf.py", "src/pkg/mid.py", "--format", "json"
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert [entry["path"] for entry in payload["changed"]] == [
        "src/pkg/leaf.py", "src/pkg/mid.py",
    ]
    assert payload["tests"] == [
        "src/pkg/test_direct.py",
        "src/pkg/test_mid.py",
        "src/pkg/test_via_helper.py",
    ]


def test_affected_tests_text_groups_hits_and_dedupes_test_list(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/leaf.py", "src/pkg/mid.py")

    assert result.exit_code == 0, result.output
    assert "src/pkg/leaf.py [M]" in result.stdout
    assert "1  src/pkg/test_direct.py" in result.stdout
    assert "src/pkg/mid.py [M]" in result.stdout
    assert "1  src/pkg/test_mid.py" in result.stdout
    assert "Tests to run (3):" in result.stdout
    assert result.stdout.count("Tests to run") == 1
    assert "src/pkg/helper.py" not in result.stdout
    assert "Static import reach only" in result.stdout


def test_affected_tests_reports_file_without_indexed_tests(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/isolated.py")

    assert result.exit_code == 0, result.output
    assert "(no indexed test imports this file)" in result.stdout
    assert "No indexed test file imports these changes." in result.stdout


def test_affected_tests_rejects_missing_or_conflicting_selectors(tmp_path):
    root = _repo(tmp_path)
    missing = _affected(root)
    assert missing.exit_code == 2 and "requires FILE arguments or --diff" in missing.stderr

    both = _affected(root, "src/pkg/leaf.py", "--diff", "HEAD")
    assert both.exit_code == 2 and "mutually exclusive" in both.stderr

    zero_depth = _affected(root, "src/pkg/leaf.py", "--depth", "0")
    assert zero_depth.exit_code == 2 and "Invalid value for '--depth'" in zero_depth.stderr


def test_affected_tests_rejects_bad_refspec(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "--diff", "does-not-exist", "--format", "json")

    assert result.exit_code == 2, result.output
    assert not result.stdout
    assert "cannot diff" in result.stderr


def test_affected_tests_preserves_partial_coverage_warning_outside_json(tmp_path):
    root = _repo(tmp_path)
    (root / "src/pkg/binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _affected(root, "src/pkg/leaf.py", "--format", "json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert "binary" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _git_repo(tmp_path):
    root = _repo(tmp_path)
    subprocess.run(["git", "init", "-b", "main", str(root)], check=True, capture_output=True)
    _git(root, "config", "user.email", "t@t.t")
    _git(root, "config", "user.name", "t")
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "base")
    _git(root, "mv", "src/pkg/leaf.py", "src/pkg/renamed.py")
    (root / "src/pkg/mid.py").write_text("from .renamed import value\n", encoding="utf-8")
    (root / "src/pkg/test_direct.py").write_text("from .renamed import value\n", encoding="utf-8")
    _git(root, "rm", "src/pkg/isolated.py")
    _git(root, "add", "-A")
    _git(root, "commit", "-m", "rename and remove")
    return root


def test_affected_tests_diff_reports_renames_modifications_and_deletions(tmp_path):
    root = _git_repo(tmp_path)
    result = _affected(root, "--diff", "HEAD~1..HEAD", "--format", "json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    changed = {entry["path"]: entry for entry in payload["changed"]}
    assert changed["src/pkg/renamed.py"]["change"] == "R"
    assert changed["src/pkg/renamed.py"]["old_path"] == "src/pkg/leaf.py"
    assert [hit["path"] for hit in changed["src/pkg/renamed.py"]["tests"]] == [
        "src/pkg/test_direct.py",
        "src/pkg/test_mid.py",
        "src/pkg/test_via_helper.py",
    ]
    assert [hit["hops"] for hit in changed["src/pkg/mid.py"]["tests"]] == [1, 2]
    assert changed["src/pkg/test_direct.py"]["tests"] == [
        {"path": "src/pkg/test_direct.py", "hops": 0},
    ]
    assert payload["unindexed"] == ["src/pkg/isolated.py"]


def test_affected_tests_diff_with_no_changes_is_empty(tmp_path):
    root = _git_repo(tmp_path)
    result = _affected(root, "--diff", "HEAD", "--format", "json")

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "root": str(root), "changed": [], "tests": [], "unindexed": [],
    }
    text = _affected(root, "--diff", "HEAD")
    assert text.exit_code == 0 and "No changed paths." in text.stdout


@pytest.mark.parametrize("url", ["https://github.com/example/repo", "git@github.com:example/repo.git"])
def test_affected_tests_rejects_urls(tmp_path, url):
    result = CliRunner().invoke(cli, ["affected-tests", url, "src/pkg/leaf.py"])
    assert result.exit_code == 2
    assert not result.stdout


def test_affected_tests_explain_json_adds_shortest_witness_paths(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/leaf.py", "--explain", "--format", "json")

    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert payload["changed"][0]["tests"] == [
        {
            "path": "src/pkg/test_direct.py",
            "hops": 1,
            "witness": ["src/pkg/test_direct.py", "src/pkg/leaf.py"],
        },
        {
            "path": "src/pkg/test_mid.py",
            "hops": 2,
            "witness": ["src/pkg/test_mid.py", "src/pkg/mid.py", "src/pkg/leaf.py"],
        },
        {
            "path": "src/pkg/test_via_helper.py",
            "hops": 3,
            "witness": [
                "src/pkg/test_via_helper.py", "src/pkg/helper.py",
                "src/pkg/mid.py", "src/pkg/leaf.py",
            ],
        },
    ]


def test_affected_tests_explain_handles_changed_test_and_depth(tmp_path):
    root = _repo(tmp_path)
    changed_test = _affected(root, "src/pkg/test_direct.py", "--explain", "--format", "json")
    assert json.loads(changed_test.stdout)["changed"][0]["tests"] == [
        {"path": "src/pkg/test_direct.py", "hops": 0, "witness": ["src/pkg/test_direct.py"]},
    ]

    limited = _affected(root, "src/pkg/leaf.py", "--explain", "--depth", "1", "--format", "json")
    assert json.loads(limited.stdout)["changed"][0]["tests"] == [
        {"path": "src/pkg/test_direct.py", "hops": 1, "witness": ["src/pkg/test_direct.py", "src/pkg/leaf.py"]},
    ]


def test_affected_tests_explain_text_and_default_shape_unchanged(tmp_path):
    root = _repo(tmp_path)
    result = _affected(root, "src/pkg/leaf.py", "--explain")
    assert result.exit_code == 0, result.output
    assert "1  src/pkg/test_direct.py" in result.stdout
    assert "via src/pkg/test_direct.py -> src/pkg/leaf.py" in result.stdout
    assert "via src/pkg/test_via_helper.py -> src/pkg/helper.py -> src/pkg/mid.py -> src/pkg/leaf.py" in result.stdout

    default = _affected(root, "src/pkg/leaf.py", "--format", "json")
    assert "witness" not in default.stdout
