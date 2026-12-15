import json

import pytest
from click.testing import CliRunner

from repowiki.cli import cli


def _repo(root, files):
    for name, body in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return root


def _check(repo, source="src/domain", target="src/adapters", *options):
    return CliRunner().invoke(cli, ["check-imports", str(repo), "--from", source, "--to", target, *options])


def test_check_imports_reports_sorted_direct_edges_in_an_acyclic_repo(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/z.py": "from adapters.state import name\n",
        "src/domain/a.py": "from adapters.state import name\nfrom adapters.client import value\n",
        "src/adapters/client.py": "value = 1\n",
        "src/adapters/state.py": "name = 'ready'\n",
    })
    args = (r".\src\domain", "src/adapters/", "--format", "json")
    result = _check(repo, *args)
    assert result.exit_code == 1, result.output
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "from": "src/domain", "to": "src/adapters",
        "violations": [
            {"importer": "src/domain/a.py", "dependency": "src/adapters/client.py"},
            {"importer": "src/domain/a.py", "dependency": "src/adapters/state.py"},
            {"importer": "src/domain/z.py", "dependency": "src/adapters/state.py"},
        ],
    }
    assert _check(repo, *args).stdout == result.stdout

    text = _check(repo, "src/domain/a.py", "src/adapters/client.py")
    assert text.exit_code == 1, text.output
    assert "src/domain/a.py -> src/adapters/client.py" in text.stdout
    assert "src/adapters/state.py" not in text.stdout


def test_check_imports_does_not_count_reverse_transitive_or_similarly_named_paths(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/policy.py": "from shared.relay import value\nfrom adapters_extra.types import name\n",
        "src/domain_extra/other.py": "from adapters.client import value\n",
        "src/adapters/client.py": "from domain.rules import value\n",
        "src/domain/rules.py": "value = 1\n",
        "src/shared/relay.py": "from adapters.client import value\n",
        "src/adapters_extra/types.py": "name = 'other'\n",
    })
    forward = _check(repo, "src/domain", "src/adapters", "--format", "json")
    assert forward.exit_code == 0 and not forward.stderr, forward.output
    assert json.loads(forward.stdout)["violations"] == []

    reverse = _check(repo, "src/adapters", "src/domain", "--format", "json")
    assert reverse.exit_code == 1, reverse.output
    assert json.loads(reverse.stdout)["violations"] == [
        {"importer": "src/adapters/client.py", "dependency": "src/domain/rules.py"},
    ]


@pytest.mark.parametrize("source,target,reason", [
    ("src/missing", "src/adapters", "matches no indexed files"),
    ("src/domain", "src/typo", "matches no indexed files"),
    ("src", "src/domain", "overlap"),
    ("", "src/adapters", "repo-relative"),
    ("/src/domain", "src/adapters", "repo-relative"),
    (r"C:\src\domain", "src/adapters", "repo-relative"),
    ("src/domain/../domain", "src/adapters", "repo-relative"),
])
def test_check_imports_rejects_invalid_scopes(tmp_path, source, target, reason):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "value = 1\n",
        "src/adapters/client.py": "value = 2\n",
    })
    result = _check(repo, source, target, "--format", "json")
    assert result.exit_code == 2 and not result.stdout, result.output
    assert reason in result.stderr


def test_check_imports_accepts_complete_scan_with_empty_package_markers(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/__init__.py": "",
        "src/domain/a.py": "value = 1\n",
        "src/adapters/__init__.py": "",
        "src/adapters/client.py": "value = 2\n",
    })
    result = _check(repo, "src/domain", "src/adapters", "--format", "json")
    assert result.exit_code == 0 and not result.stderr, result.output
    assert json.loads(result.stdout) == {
        "from": "src/domain", "to": "src/adapters", "violations": [],
    }


@pytest.mark.parametrize("has_violation,exit_code", [(False, 2), (True, 1)])
def test_check_imports_does_not_pass_on_partial_coverage(tmp_path, has_violation, exit_code):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "from adapters.client import value\n" if has_violation else "value = 1\n",
        "src/adapters/client.py": "value = 2\n",
    })
    (repo / "src/domain/binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _check(repo, "src/domain", "src/adapters", "--format", "json")
    assert result.exit_code == exit_code, result.output
    payload = json.loads(result.stdout)
    assert bool(payload["violations"]) == has_violation
    assert "binary" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr


def _check_rules(repo, rules, *options):
    path = repo / "import-rules.json"
    path.write_text(json.dumps(rules), encoding="utf-8")
    return CliRunner().invoke(cli, ["check-imports", str(repo), "--rules", str(path), *options])


def test_check_imports_rules_evaluate_all_boundaries_with_one_scan(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "from adapters.client import value\nfrom shared.policy import rule\n",
        "src/adapters/client.py": "value = 1\n",
        "src/shared/policy.py": "rule = 1\n",
    })
    from repowiki.cli import _scan_import_graph

    calls = 0

    def counted_scan(path):
        nonlocal calls
        calls += 1
        return _scan_import_graph(path)

    monkeypatch.setattr("repowiki.cli._scan_import_graph", counted_scan)
    rules = [
        {"from": "src/shared", "to": "src/adapters"},
        {"from": "src/domain", "to": "src/adapters"},
    ]
    result = _check_rules(repo, rules, "--format", "json")
    assert result.exit_code == 1, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "rules": [
            {"from": "src/shared", "to": "src/adapters", "violations": []},
            {
                "from": "src/domain", "to": "src/adapters",
                "violations": [{"importer": "src/domain/a.py", "dependency": "src/adapters/client.py"}],
            },
        ],
    }
    assert calls == 1

    text = _check_rules(repo, rules)
    assert text.exit_code == 1
    assert "src/shared -> src/adapters" in text.stdout
    assert "src/domain/a.py -> src/adapters/client.py" in text.stdout


@pytest.mark.parametrize("rules", [
    [],
    [{"from": "src/domain"}],
    [{"from": "src/domain", "to": "src/adapters", "unexpected": True}],
    [
        {"from": "src/domain", "to": "src/adapters"},
        {"from": "src/domain/", "to": "src/adapters/"},
    ],
])
def test_check_imports_rejects_invalid_rule_files_before_scanning(tmp_path, monkeypatch, rules):
    repo = _repo(tmp_path, {"src/domain/a.py": "value = 1\n", "src/adapters/client.py": "value = 2\n"})
    monkeypatch.setattr("repowiki.cli._scan_import_graph", lambda _: (_ for _ in ()).throw(AssertionError("must not scan")))
    result = _check_rules(repo, rules, "--format", "json")
    assert result.exit_code == 2 and not result.stdout, result.output


def test_check_imports_rejects_rule_scope_errors_and_option_combinations(tmp_path):
    repo = _repo(tmp_path, {"src/domain/a.py": "value = 1\n", "src/adapters/client.py": "value = 2\n"})
    overlap = _check_rules(repo, [{"from": "src", "to": "src/domain"}], "--format", "json")
    assert overlap.exit_code == 2 and "overlap" in overlap.stderr
    missing = _check_rules(repo, [{"from": "src/missing", "to": "src/adapters"}], "--format", "json")
    assert missing.exit_code == 2 and "matches no indexed files" in missing.stderr
    combined = CliRunner().invoke(
        cli,
        ["check-imports", str(repo), "--from", "src/domain", "--to", "src/adapters", "--rules", str(repo / "import-rules.json")],
    )
    assert combined.exit_code == 2 and "mutually exclusive" in combined.stderr
    old_form_missing = CliRunner().invoke(cli, ["check-imports", str(repo)])
    assert old_form_missing.exit_code == 2 and "requires --from and --to" in old_form_missing.stderr


def test_check_imports_rules_partial_coverage_does_not_hide_violations(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "from adapters.client import value\n",
        "src/adapters/client.py": "value = 2\n",
        "src/shared/policy.py": "rule = 1\n",
    })
    (repo / "src/domain/binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _check_rules(
        repo,
        [
            {"from": "src/shared", "to": "src/adapters"},
            {"from": "src/domain", "to": "src/adapters"},
        ],
        "--format", "json",
    )
    assert result.exit_code == 1, result.output
    payload = json.loads(result.stdout)
    assert payload["rules"][0]["violations"] == []
    assert payload["rules"][1]["violations"] == [{"importer": "src/domain/a.py", "dependency": "src/adapters/client.py"}]
    assert "binary" in payload["partial_coverage"]


def test_check_imports_rejects_malformed_rules_json(tmp_path):
    repo = _repo(tmp_path, {"src/domain/a.py": "value = 1\n", "src/adapters/client.py": "value = 2\n"})
    path = repo / "broken.json"
    path.write_text("{not-json", encoding="utf-8")
    result = CliRunner().invoke(cli, ["check-imports", str(repo), "--rules", str(path), "--format", "json"])
    assert result.exit_code == 2 and not result.stdout
    assert "invalid rules file" in result.stderr


def test_check_imports_transitive_reports_one_shortest_chain_per_source_file(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/report.py": "from shared.normalize import clean\n",
        "src/domain/direct.py": "from adapters.client import value\n",
        "src/domain/quiet.py": "value = 1\n",
        "src/shared/normalize.py": "from adapters.client import value\n",
        "src/adapters/client.py": "value = 2\n",
    })
    direct = _check(repo, "src/domain", "src/adapters", "--format", "json")
    assert direct.exit_code == 1
    assert json.loads(direct.stdout)["violations"] == [
        {"importer": "src/domain/direct.py", "dependency": "src/adapters/client.py"},
    ]

    result = _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json")
    assert result.exit_code == 1, result.output
    assert not result.stderr
    assert json.loads(result.stdout) == {
        "from": "src/domain", "to": "src/adapters",
        "violations": [
            {
                "importer": "src/domain/direct.py", "dependency": "src/adapters/client.py",
                "path": ["src/domain/direct.py", "src/adapters/client.py"],
            },
            {
                "importer": "src/domain/report.py", "dependency": "src/adapters/client.py",
                "path": ["src/domain/report.py", "src/shared/normalize.py", "src/adapters/client.py"],
            },
        ],
    }

    text = _check(repo, "src/domain", "src/adapters", "--transitive")
    assert text.exit_code == 1
    assert "2 import chain violation(s):" in text.stdout
    assert "src/domain/report.py -> src/shared/normalize.py -> src/adapters/client.py" in text.stdout


def test_check_imports_transitive_witness_is_deterministic_across_equal_length_chains(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/origin.py": "from shared.beta import b\nfrom shared.alpha import a\n",
        "src/shared/alpha.py": "from adapters.client import value\na = 1\n",
        "src/shared/beta.py": "from adapters.client import value\nb = 1\n",
        "src/adapters/client.py": "value = 2\n",
    })
    first = _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json")
    assert first.exit_code == 1, first.output
    assert json.loads(first.stdout)["violations"] == [{
        "importer": "src/domain/origin.py", "dependency": "src/adapters/client.py",
        "path": ["src/domain/origin.py", "src/shared/alpha.py", "src/adapters/client.py"],
    }]
    assert _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json").stdout == first.stdout


def test_check_imports_transitive_takes_the_short_chain_and_survives_cycles(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/origin.py": "from shared.middle import step\n",
        "src/shared/middle.py": "from domain.origin import anything\nfrom adapters.client import value\nstep = 1\n",
        "src/shared/detour.py": "from shared.middle import step\n",
        "src/adapters/client.py": "value = 2\n",
    })
    result = _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["violations"] == [{
        "importer": "src/domain/origin.py", "dependency": "src/adapters/client.py",
        "path": ["src/domain/origin.py", "src/shared/middle.py", "src/adapters/client.py"],
    }]


def test_check_imports_transitive_ignores_reverse_reachability_and_similar_names(tmp_path):
    repo = _repo(tmp_path, {
        "src/domain/rules.py": "value = 1\n",
        "src/domain_extra/other.py": "from shared.relay import value\n",
        "src/shared/relay.py": "from adapters.client import value\n",
        "src/adapters/client.py": "from domain.rules import value\n",
    })
    result = _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["violations"] == []


def test_check_imports_transitive_rules_share_one_scan(tmp_path, monkeypatch):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "from shared.policy import rule\n",
        "src/shared/policy.py": "from adapters.client import value\nrule = 1\n",
        "src/adapters/client.py": "value = 1\n",
    })
    from repowiki.cli import _scan_import_graph

    calls = 0

    def counted_scan(path):
        nonlocal calls
        calls += 1
        return _scan_import_graph(path)

    monkeypatch.setattr("repowiki.cli._scan_import_graph", counted_scan)
    rules = [
        {"from": "src/adapters", "to": "src/domain"},
        {"from": "src/domain", "to": "src/adapters"},
    ]
    result = _check_rules(repo, rules, "--transitive", "--format", "json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout) == {
        "rules": [
            {"from": "src/adapters", "to": "src/domain", "violations": []},
            {
                "from": "src/domain", "to": "src/adapters",
                "violations": [{
                    "importer": "src/domain/a.py", "dependency": "src/adapters/client.py",
                    "path": ["src/domain/a.py", "src/shared/policy.py", "src/adapters/client.py"],
                }],
            },
        ],
    }
    assert calls == 1
    text = _check_rules(repo, rules, "--transitive")
    assert "src/adapters -> src/domain: no import chains found" in text.stdout
    assert "src/domain -> src/adapters: 1 import chain violation(s)" in text.stdout


@pytest.mark.parametrize("has_violation,exit_code", [(False, 2), (True, 1)])
def test_check_imports_transitive_does_not_pass_on_partial_coverage(tmp_path, has_violation, exit_code):
    repo = _repo(tmp_path, {
        "src/domain/a.py": "from shared.relay import value\n" if has_violation else "value = 1\n",
        "src/shared/relay.py": "from adapters.client import value\n",
        "src/adapters/client.py": "value = 2\n",
    })
    (repo / "src/domain/binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    result = _check(repo, "src/domain", "src/adapters", "--transitive", "--format", "json")
    assert result.exit_code == exit_code, result.output
    payload = json.loads(result.stdout)
    assert bool(payload["violations"]) == has_violation
    assert "binary" in payload["partial_coverage"]
    assert "Partial coverage:" in result.stderr
