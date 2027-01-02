"""Smoke tests — import every public module so CI at least fails on
ImportError regressions. Real unit tests can grow inside this directory."""
import importlib


def test_package_imports():
    m = importlib.import_module("repowiki")
    assert m is not None


def test_cli_entrypoint_imports():
    importlib.import_module("repowiki.cli")


def test_version_string():
    m = importlib.import_module("repowiki")
    v = getattr(m, "__version__", None)
    assert v is None or isinstance(v, str)


def check_installed_trace(wheel):
    import hashlib
    import json
    import os
    import subprocess
    import sysconfig
    from importlib.metadata import version
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from zipfile import ZipFile

    import repowiki

    package = Path(repowiki.__file__).resolve().parent
    assert package.is_relative_to(Path(sysconfig.get_path("purelib")).resolve())
    assert repowiki.__version__ == version("repowiki")
    assert (package / "server/static/index.html").is_file()
    with ZipFile(wheel) as archive:
        for source in (
            "cli.py",
            "core/graph.py",
            "core/callgraph.py",
            "core/affected.py",
            "core/testmap.py",
            "core/deadcode.py",
            "core/unusedimports.py",
            "core/dataflow.py",
            "core/symbols.py",
            "core/relative_imports.py",
            "core/inheritance.py",
            "core/complexity.py",
            "core/duplicates.py",
            "core/coupling.py",
            "core/envvars.py",
            "core/hotspots.py",
            "core/docstrings.py",
            "core/annotations.py",
            "core/todos.py",
            "core/exceptions.py",
            "core/secret_audit.py",
            "core/debuggers.py",
            "core/mutable_defaults.py",
            "core/unsafe_calls.py",
            "core/weak_hashes.py",
            "core/identity_comparisons.py",
            "core/blocking_calls.py",
            "core/call_cycles.py",
            "server/routers/wiki.py",
            "server/routers/insights.py",
        ):
            assert (package / source).read_bytes() == archive.read(f"repowiki/{source}")
    cli = Path(sysconfig.get_path("scripts")) / ("repowiki.exe" if os.name == "nt" else "repowiki")
    with TemporaryDirectory(prefix="repowiki-wheel-trace-") as work:
        repo = Path(work) / "fixture"
        entry = "packages/service/src/service/entry.py"
        middle = "packages/service/src/service/middle.py"
        leaf = "packages/rules/src/rules/leaf.py"
        files = {
            "packages/service/pyproject.toml": '[project]\nname = "service"\nversion = "1.0"\n',
            "packages/rules/pyproject.toml": '[project]\nname = "rules"\nversion = "1.0"\n',
            "packages/rules/src/rules/__init__.py": "",
            entry: "from .middle import value\n",
            middle: (
                "from rules.leaf import value, score\n\n"
                "def evaluate():\n"
                "    return value + score()\n\n"
                "def wrapper():\n"
                "    return evaluate()\n"
            ),
            leaf: "value = 1\n\ndef score():\n    return 1\n",
        }
        for name, text in files.items():
            file = repo / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        env = {**os.environ, "HOME": work, "USERPROFILE": work}
        env.pop("PYTHONPATH", None)
        result = subprocess.run(
            [str(cli), "trace", str(repo), entry, leaf, "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not result.stderr, result.stderr
        assert json.loads(result.stdout) == {
            "source": entry, "target": leaf, "path": [entry, middle, leaf], "hops": 2,
        }
        impact = subprocess.run(
            [str(cli), "impact", str(repo), leaf, "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not impact.stderr, impact.stderr
        assert json.loads(impact.stdout) == {
            "file": leaf,
            "dependents": [{"path": middle, "distance": 1}, {"path": entry, "distance": 2}],
            "direct": 1, "total": 2,
        }
        cycle_command = [str(cli), "cycles", str(repo), "--check", "--format", "json"]
        acyclic = subprocess.run(
            cycle_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not acyclic.stderr and json.loads(acyclic.stdout) == {"cycles": []}
        boundary_command = [
            str(cli), "check-imports", str(repo), "--from", "packages/rules",
            "--to", "packages/service", "--format", "json",
        ]
        checked = subprocess.run(
            boundary_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not checked.stderr and json.loads(checked.stdout)["violations"] == []
        entry_direct = subprocess.run(
            [str(cli), "check-imports", str(repo), "--from", entry, "--to", "packages/rules", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not entry_direct.stderr and json.loads(entry_direct.stdout)["violations"] == []
        entry_transitive = subprocess.run(
            [str(cli), "check-imports", str(repo), "--from", entry, "--to", "packages/rules",
             "--transitive", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert entry_transitive.returncode == 1 and not entry_transitive.stderr, entry_transitive
        assert json.loads(entry_transitive.stdout)["violations"] == [
            {"importer": entry, "dependency": leaf, "path": [entry, middle, leaf]},
        ]
        reverse_transitive = subprocess.run(
            [str(cli), "check-imports", str(repo), "--from", "packages/rules", "--to", entry,
             "--transitive", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not reverse_transitive.stderr and json.loads(reverse_transitive.stdout)["violations"] == []
        rules_file = Path(work) / "import-rules.json"
        rules_file.write_text(json.dumps([
            {"from": "packages/rules", "to": "packages/service"},
            {"from": "packages/service/src/service", "to": "packages/rules/src/rules"},
        ]), encoding="utf-8")
        rules_result = subprocess.run(
            [str(cli), "check-imports", str(repo), "--rules", str(rules_file), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert rules_result.returncode == 1 and not rules_result.stderr, rules_result
        assert json.loads(rules_result.stdout)["rules"] == [
            {"from": "packages/rules", "to": "packages/service", "violations": []},
            {
                "from": "packages/service/src/service", "to": "packages/rules/src/rules",
                "violations": [{"importer": middle, "dependency": leaf}],
            },
        ]
        graph_result = subprocess.run(
            [str(cli), "graph", str(repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not graph_result.stderr
        graph_payload = json.loads(graph_result.stdout)
        assert graph_payload["edges"] == [
            {"importer": entry, "dependency": middle},
            {"importer": middle, "dependency": leaf},
        ]
        assert {row["path"] for row in graph_payload["files"]} >= {entry, middle, leaf}
        hotspots_result = subprocess.run(
            [str(cli), "hotspots", str(repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not hotspots_result.stderr, hotspots_result.stderr
        # The fixture is not a git repo, so the installed command must report
        # thin history instead of ranking files.
        assert json.loads(hotspots_result.stdout) == {
            "root": str(repo), "commits": 0, "source": None, "available": False, "entries": [],
        }
        callers_result = subprocess.run(
            [str(cli), "callers", str(repo), f"{leaf}:score", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not callers_result.stderr
        assert json.loads(callers_result.stdout) == {
            "symbol": f"{leaf}:score", "callers": [f"{middle}:evaluate"],
        }
        callers_transitive = subprocess.run(
            [str(cli), "callers", str(repo), f"{leaf}:score", "--transitive", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not callers_transitive.stderr
        assert json.loads(callers_transitive.stdout) == {
            "symbol": f"{leaf}:score",
            "callers": [
                {
                    "caller": f"{middle}:evaluate", "hops": 1,
                    "path": [f"{middle}:evaluate", f"{leaf}:score"],
                },
                {
                    "caller": f"{middle}:wrapper", "hops": 2,
                    "path": [f"{middle}:wrapper", f"{middle}:evaluate", f"{leaf}:score"],
                },
            ],
        }
        callees_transitive = subprocess.run(
            [str(cli), "callees", str(repo), f"{middle}:wrapper", "--transitive", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not callees_transitive.stderr
        assert json.loads(callees_transitive.stdout) == {
            "symbol": f"{middle}:wrapper",
            "callees": [
                {
                    "callee": f"{middle}:evaluate", "hops": 1,
                    "path": [f"{middle}:wrapper", f"{middle}:evaluate"],
                },
                {
                    "callee": f"{leaf}:score", "hops": 2,
                    "path": [f"{middle}:wrapper", f"{middle}:evaluate", f"{leaf}:score"],
                },
            ],
        }
        callpath_result = subprocess.run(
            [str(cli), "callpath", str(repo), f"{middle}:evaluate", f"{leaf}:score", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not callpath_result.stderr
        assert json.loads(callpath_result.stdout) == {
            "source": f"{middle}:evaluate", "target": f"{leaf}:score",
            "path": [f"{middle}:evaluate", f"{leaf}:score"], "hops": 1,
        }
        no_route = subprocess.run(
            [str(cli), "callpath", str(repo), f"{leaf}:score", f"{middle}:evaluate", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not no_route.stderr
        assert json.loads(no_route.stdout)["path"] is None
        symbols_result = subprocess.run(
            [str(cli), "symbols", str(repo), "score", "--format", "json"],
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=20,
        )
        assert not symbols_result.stderr
        symbols_payload = json.loads(symbols_result.stdout)
        assert symbols_payload["total"] == symbols_payload["count"] == 1
        assert symbols_payload["symbols"] == [
            {
                "path": leaf,
                "name": "score",
                "qualified_name": "score",
                "kind": "function",
                "signature": "def score()",
                "line": 3,
                "end_line": 4,
            }
        ]
        testmap_result = subprocess.run(
            [str(cli), "testmap", str(repo), "--check", "--format", "json"],
            cwd=work,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=20,
        )
        assert testmap_result.returncode == 1 and not testmap_result.stderr, (
            testmap_result
        )
        testmap_payload = json.loads(testmap_result.stdout)
        assert testmap_payload["sources"] == []
        assert set(testmap_payload["untested_sources"]) >= {entry, middle, leaf}
        assert testmap_payload["counts"]["test_files"] == 0
        binary = repo / "binary.py"
        binary.write_bytes(b"\x00\x7f\x01" * 16)
        incomplete = subprocess.run(
            boundary_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert incomplete.returncode == 2 and "Partial coverage:" in incomplete.stderr, incomplete
        assert "binary" in json.loads(incomplete.stdout)["partial_coverage"]
        binary.unlink()
        (repo / leaf).write_text("from service.entry import value\n", encoding="utf-8")
        violation = subprocess.run(
            boundary_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert violation.returncode == 1 and not violation.stderr, violation
        assert json.loads(violation.stdout)["violations"] == [{"importer": leaf, "dependency": entry}]
        cyclic = subprocess.run(
            cycle_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert cyclic.returncode == 1 and not cyclic.stderr, cyclic
        assert json.loads(cyclic.stdout) == {"cycles": [
            {"files": [leaf, entry, middle], "witness": [leaf, entry, middle, leaf]},
        ]}
        relative_command = [str(cli), "relative-imports", str(repo), "--check", "--format", "json"]
        relative_clean = subprocess.run(
            relative_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not relative_clean.stderr
        assert json.loads(relative_clean.stdout) == {
            "root": str(repo), "checked": 1, "unresolved": [],
        }
        with (repo / entry).open("a", encoding="utf-8") as handle:
            handle.write("from .missing import value\n")
        relative_broken = subprocess.run(
            relative_command, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert relative_broken.returncode == 1 and not relative_broken.stderr
        assert json.loads(relative_broken.stdout) == {
            "root": str(repo), "checked": 2,
            "unresolved": [{
                "path": entry, "line": 2, "module": ".missing",
                "target": "packages/service/src/service/missing", "reason": "not_found",
            }],
        }

        inheritance_repo = Path(work) / "inheritance-fixture"
        (inheritance_repo / "pkg").mkdir(parents=True)
        (inheritance_repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (inheritance_repo / "pkg" / "base.py").write_text(
            "class Animal:\n    pass\n\n\ndef classify(value):\n    if value:\n        return 1\n    return 0\n",
            encoding="utf-8",
        )
        (inheritance_repo / "pkg" / "dog.py").write_text(
            "from .base import Animal\n\nclass Dog(Animal):\n    pass\n", encoding="utf-8"
        )
        inheritance_result = subprocess.run(
            [str(cli), "inheritance", str(inheritance_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not inheritance_result.stderr
        inheritance_cli = json.loads(inheritance_result.stdout)
        assert inheritance_cli["counts"]["resolved_bases"] == 1
        assert inheritance_cli["classes"][1]["resolved_bases"] == ["pkg/base.py:Animal"]
        complexity_result = subprocess.run(
            [str(cli), "complexity", str(inheritance_repo), "--min-complexity", "2", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not complexity_result.stderr
        complexity_cli = json.loads(complexity_result.stdout)
        assert complexity_cli["counts"]["functions"] == 1
        assert complexity_cli["counts"]["matched"] == 1
        assert complexity_cli["functions"] == [{
            "path": "pkg/base.py", "name": "classify", "qualified_name": "classify", "kind": "function",
            "signature": "def classify(value)", "line": 5, "end_line": 8, "complexity": 2, "is_async": False,
        }]
        duplicates_repo = Path(work) / "wheel-duplicates"
        (duplicates_repo / "pkg").mkdir(parents=True)
        body = "    value = value.strip()\n    parts = value.split()\n    return ' '.join(parts)\n"
        (duplicates_repo / "pkg" / "first.py").write_text(f"def normalize(value):\n{body}", encoding="utf-8")
        (duplicates_repo / "pkg" / "second.py").write_text(
            f"def clean(value):\n    '''Different docs.'''\n{body}", encoding="utf-8"
        )
        duplicates_result = subprocess.run(
            [str(cli), "duplicates", str(duplicates_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not duplicates_result.stderr
        duplicates_cli = json.loads(duplicates_result.stdout)
        assert duplicates_cli["counts"] == {
            "python_files": 2, "functions": 2, "duplicate_groups": 1,
            "duplicated_functions": 2, "parse_errors": 0,
            "matched": 1, "reported": 1,
        }
        assert duplicates_cli["groups"][0]["lines"] == 4
        assert duplicates_cli["groups"][0]["is_async"] is False
        assert len(duplicates_cli["groups"][0]["fingerprint"]) == 12
        assert [item["qualified_name"] for item in duplicates_cli["groups"][0]["occurrences"]] == ["normalize", "clean"]

        coupling_repo = Path(work) / "wheel-coupling"
        (coupling_repo / "api").mkdir(parents=True)
        (coupling_repo / "core").mkdir()
        (coupling_repo / "api" / "handler.py").write_text(
            "from core.engine import run\n", encoding="utf-8"
        )
        (coupling_repo / "core" / "engine.py").write_text(
            "def run():\n    return 1\n", encoding="utf-8"
        )
        coupling_result = subprocess.run(
            [str(cli), "coupling", str(coupling_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not coupling_result.stderr
        coupling_cli = json.loads(coupling_result.stdout)
        assert coupling_cli["counts"] == {"modules": 2, "files": 2, "inter_module_edges": 1}
        assert coupling_cli["modules"] == [
            {
                "module": "api", "files": 1, "afferent": 0, "efferent": 1, "instability": 1.0,
                "imports": ["core"], "imported_by": [],
            },
            {
                "module": "core", "files": 1, "afferent": 1, "efferent": 0, "instability": 0.0,
                "imports": [], "imported_by": ["api"],
            },
        ]

        env_repo = Path(work) / "wheel-env-vars"
        env_repo.mkdir()
        (env_repo / "app.py").write_text('import os\nos.getenv("WHEEL_ENV")\n', encoding="utf-8")
        env_result = subprocess.run(
            [str(cli), "env-vars", str(env_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not env_result.stderr
        env_cli = json.loads(env_result.stdout)
        assert env_cli["variables"][0]["name"] == "WHEEL_ENV"
        assert env_cli["variables"][0]["usages"][0]["line"] == 2
        assert env_cli["counts"]["variables"] == 1

        docstrings_repo = Path(work) / "wheel-docstrings"
        docstrings_repo.mkdir()
        (docstrings_repo / "core.py").write_text(
            '"""Module."""\n\n\ndef documented():\n    """Yes."""\n    return 1\n\n\ndef missing():\n    pass\n',
            encoding="utf-8",
        )
        docstrings_result = subprocess.run(
            [str(cli), "docstrings", str(docstrings_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not docstrings_result.stderr
        docstrings_cli = json.loads(docstrings_result.stdout)
        assert docstrings_cli["counts"]["missing"] == 1
        assert docstrings_cli["missing"][0]["name"] == "missing"
        docstrings_check = subprocess.run(
            [str(cli), "docstrings", str(docstrings_repo), "--check", "--min-coverage", "80"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert docstrings_check.returncode == 1

        annotations_repo = Path(work) / "wheel-annotations"
        annotations_repo.mkdir()
        (annotations_repo / "core.py").write_text(
            "def typed(value: int) -> int:\n    return value\n\n\ndef missing(payload):\n    return payload\n",
            encoding="utf-8",
        )
        annotations_result = subprocess.run(
            [str(cli), "annotations", str(annotations_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not annotations_result.stderr, annotations_result.stderr
        annotations_cli = json.loads(annotations_result.stdout)
        assert annotations_cli["counts"]["coverage"] == 0.5
        assert annotations_cli["counts"]["missing"] == 1
        assert annotations_cli["missing"][0]["name"] == "missing"
        assert annotations_cli["missing"][0]["missing_parameters"] == ["payload"]
        assert annotations_cli["missing"][0]["missing_return"] is True
        annotations_check = subprocess.run(
            [str(cli), "annotations", str(annotations_repo), "--check", "--min-coverage", "80"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert annotations_check.returncode == 1

        exceptions_repo = Path(work) / "wheel-exceptions"
        exceptions_repo.mkdir()
        (exceptions_repo / "core.py").write_text(
            "def run():\n    try:\n        work()\n    except Exception:\n        pass\n",
            encoding="utf-8",
        )
        exceptions_result = subprocess.run(
            [str(cli), "exceptions", str(exceptions_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not exceptions_result.stderr, exceptions_result.stderr
        exceptions_cli = json.loads(exceptions_result.stdout)
        assert exceptions_cli["counts"]["flagged"] == 1
        assert exceptions_cli["counts"]["broad"] == 1
        assert exceptions_cli["counts"]["pass_only"] == 1
        assert exceptions_cli["findings"] == [{
            "path": "core.py", "line": 4, "exception": "Exception", "kinds": ["broad", "pass-only"],
        }]

        todos_repo = Path(work) / "wheel-todos"
        todos_repo.mkdir()
        (todos_repo / "core.py").write_text(
            '# TODO: finish endpoint\nvalue = "FIXME: ignored"\n# FIXME(owner): retry later\n',
            encoding="utf-8",
        )
        todos_result = subprocess.run(
            [str(cli), "todos", str(todos_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not todos_result.stderr, todos_result.stderr
        todos_cli = json.loads(todos_result.stdout)
        assert todos_cli["counts"]["markers"] == 2
        assert todos_cli["counts"]["tags"]["TODO"] == 1
        assert todos_cli["counts"]["tags"]["FIXME"] == 1
        assert todos_cli["findings"] == [
            {"path": "core.py", "line": 1, "column": 1, "tag": "TODO", "text": "finish endpoint"},
            {"path": "core.py", "line": 3, "column": 1, "tag": "FIXME", "text": "(owner): retry later"},
        ]

        secret_token = "ghp_" + "".join(chr(65 + index % 26) for index in range(36))
        secrets_repo = Path(work) / "wheel-secrets"
        secrets_repo.mkdir()
        (secrets_repo / "core.py").write_text(
            f"token = 'placeholder-token'\ngithub = '{secret_token}'\n",
            encoding="utf-8",
        )
        secrets_result = subprocess.run(
            [str(cli), "secrets", str(secrets_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not secrets_result.stderr, secrets_result.stderr
        assert secret_token not in secrets_result.stdout
        secrets_cli = json.loads(secrets_result.stdout)
        assert secrets_cli["counts"]["findings"] == 1
        assert secrets_cli["counts"]["kinds"]["github-token"] == 1
        assert secrets_cli["findings"] == [{
            "path": "core.py", "line": 2, "column": 11, "kind": "github-token", "identifier": None,
        }]
        secrets_check = subprocess.run(
            [str(cli), "secrets", str(secrets_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert secrets_check.returncode == 1

        debuggers_repo = Path(work) / "wheel-debuggers"
        debuggers_repo.mkdir()
        (debuggers_repo / "core.py").write_text(
            "import pdb\npdb.set_trace()\nbreakpoint()\n",
            encoding="utf-8",
        )
        debuggers_result = subprocess.run(
            [str(cli), "debuggers", str(debuggers_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not debuggers_result.stderr, debuggers_result.stderr
        debuggers_cli = json.loads(debuggers_result.stdout)
        assert debuggers_cli["counts"]["findings"] == 2
        assert debuggers_cli["counts"]["kinds"]["set_trace"] == 1
        assert debuggers_cli["counts"]["kinds"]["breakpoint"] == 1
        assert debuggers_cli["findings"] == [
            {"path": "core.py", "line": 2, "column": 1, "kind": "set_trace"},
            {"path": "core.py", "line": 3, "column": 1, "kind": "breakpoint"},
        ]
        debuggers_check = subprocess.run(
            [str(cli), "debuggers", str(debuggers_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert debuggers_check.returncode == 1

        mutable_repo = Path(work) / "wheel-mutable-defaults"
        mutable_repo.mkdir()
        (mutable_repo / "core.py").write_text(
            "from collections import deque\n\ndef handler(a=[], *, b=deque()):\n    return a\n",
            encoding="utf-8",
        )
        mutable_result = subprocess.run(
            [str(cli), "mutable-defaults", str(mutable_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not mutable_result.stderr, mutable_result.stderr
        mutable_cli = json.loads(mutable_result.stdout)
        assert mutable_cli["counts"]["findings"] == 2
        assert mutable_cli["counts"]["kinds"]["list"] == 1
        assert mutable_cli["counts"]["kinds"]["deque"] == 1
        assert [
            (item["path"], item["line"], item["function"], item["argument"], item["kind"])
            for item in mutable_cli["findings"]
        ] == [
            ("core.py", 3, "handler", "a", "list"),
            ("core.py", 3, "handler", "b", "deque"),
        ]
        mutable_check = subprocess.run(
            [str(cli), "mutable-defaults", str(mutable_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert mutable_check.returncode == 1

        unsafe_repo = Path(work) / "wheel-unsafe-calls"
        unsafe_repo.mkdir()
        (unsafe_repo / "core.py").write_text(
            "import os\nimport pickle\nimport subprocess\n"
            "os.system('ls')\nsubprocess.run(['ls'], shell=True)\n"
            "subprocess.run(['ls'])\npickle.loads(b'')\n",
            encoding="utf-8",
        )
        unsafe_result = subprocess.run(
            [str(cli), "unsafe-calls", str(unsafe_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not unsafe_result.stderr, unsafe_result.stderr
        unsafe_cli = json.loads(unsafe_result.stdout)
        assert unsafe_cli["counts"]["findings"] == 3
        assert unsafe_cli["counts"]["kinds"] == {
            "eval": 0, "exec": 0, "shell": 2, "deserialization": 1,
        }
        assert [
            (item["path"], item["line"], item["kind"], item["function"])
            for item in unsafe_cli["findings"]
        ] == [
            ("core.py", 4, "shell", "os.system"),
            ("core.py", 5, "shell", "subprocess.run"),
            ("core.py", 7, "deserialization", "pickle.loads"),
        ]
        unsafe_check = subprocess.run(
            [str(cli), "unsafe-calls", str(unsafe_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert unsafe_check.returncode == 1

        weak_hash_repo = Path(work) / "wheel-weak-hashes"
        weak_hash_repo.mkdir()
        (weak_hash_repo / "core.py").write_text(
            "import hashlib\n"
            "hashlib.md5(b'x')\nhashlib.new('sha1')\n"
            "hashlib.md5(b'safe', usedforsecurity=False)\nhashlib.sha256(b'ok')\n",
            encoding="utf-8",
        )
        weak_hash_result = subprocess.run(
            [str(cli), "weak-hashes", str(weak_hash_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not weak_hash_result.stderr, weak_hash_result.stderr
        weak_hash_cli = json.loads(weak_hash_result.stdout)
        assert weak_hash_cli["counts"]["findings"] == 2
        assert weak_hash_cli["counts"]["algorithms"] == {"md5": 1, "sha1": 1}
        assert [
            (item["path"], item["line"], item["algorithm"], item["function"])
            for item in weak_hash_cli["findings"]
        ] == [
            ("core.py", 2, "md5", "hashlib.md5"),
            ("core.py", 3, "sha1", "hashlib.new"),
        ]
        weak_hash_check = subprocess.run(
            [str(cli), "weak-hashes", str(weak_hash_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert weak_hash_check.returncode == 1

        identity_repo = Path(work) / "wheel-identity-comparisons"
        identity_repo.mkdir()
        (identity_repo / "core.py").write_text(
            'name = "x"\n'
            'mode is "ready"\n'
            "status is not 2\n"
            'token is f"id-{name}"\n'
            "value is None\n"
            "flag is True\n",
            encoding="utf-8",
        )
        identity_result = subprocess.run(
            [str(cli), "identity-comparisons", str(identity_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not identity_result.stderr, identity_result.stderr
        identity_cli = json.loads(identity_result.stdout)
        assert identity_cli["counts"]["findings"] == 3
        assert identity_cli["counts"]["kinds"] == {
            "string": 2, "bytes": 0, "number": 1, "container": 0, "constant": 0,
        }
        assert [
            (item["path"], item["line"], item["operator"], item["kind"])
            for item in identity_cli["findings"]
        ] == [
            ("core.py", 2, "is", "string"),
            ("core.py", 3, "is not", "number"),
            ("core.py", 4, "is", "string"),
        ]
        identity_check = subprocess.run(
            [str(cli), "identity-comparisons", str(identity_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert identity_check.returncode == 1

        blocking_repo = Path(work) / "wheel-blocking-calls"
        blocking_repo.mkdir()
        (blocking_repo / "core.py").write_text(
            "import asyncio\n"
            "import time\n"
            "\n"
            "async def handler():\n"
            "    time.sleep(1)\n"
            "    await asyncio.sleep(0)\n"
            "\n"
            "async def clean():\n"
            "    await asyncio.sleep(0)\n",
            encoding="utf-8",
        )
        blocking_result = subprocess.run(
            [str(cli), "blocking-calls", str(blocking_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not blocking_result.stderr, blocking_result.stderr
        blocking_cli = json.loads(blocking_result.stdout)
        assert blocking_cli["counts"]["findings"] == 1
        assert blocking_cli["counts"]["kinds"] == {
            "sleep": 1, "sync-http": 0, "blocking-subprocess": 0, "blocking-io": 0,
        }
        assert blocking_cli["findings"] == [
            {"path": "core.py", "line": 5, "column": 5, "kind": "sleep", "function": "handler", "callee": "time.sleep"},
        ]
        blocking_check = subprocess.run(
            [str(cli), "blocking-calls", str(blocking_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert blocking_check.returncode == 1

        call_cycle_repo = Path(work) / "wheel-call-cycles"
        call_cycle_repo.mkdir()
        (call_cycle_repo / "core.py").write_text(
            "def first():\n    second()\n\ndef second():\n    first()\n\n"
            "def recursive():\n    recursive()\n",
            encoding="utf-8",
        )
        call_cycle_result = subprocess.run(
            [str(cli), "call-cycles", str(call_cycle_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not call_cycle_result.stderr, call_cycle_result.stderr
        call_cycle_cli = json.loads(call_cycle_result.stdout)
        assert call_cycle_cli["counts"]["cycles"] == 2
        assert call_cycle_cli["cycles"] == [
            {
                "functions": ["core.py:first", "core.py:second"],
                "witness": ["core.py:first", "core.py:second", "core.py:first"],
            },
            {
                "functions": ["core.py:recursive"],
                "witness": ["core.py:recursive", "core.py:recursive"],
            },
        ]
        call_cycle_check = subprocess.run(
            [str(cli), "call-cycles", str(call_cycle_repo), "--check"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=20,
        )
        assert call_cycle_check.returncode == 1

        owners_repo = Path(work) / "wheel-owners"
        owners_repo.mkdir()
        (owners_repo / "core.py").write_text("value = 1\n", encoding="utf-8")
        subprocess.run(
            ["git", "init", "-b", "main", str(owners_repo)], check=True, capture_output=True
        )
        subprocess.run(
            ["git", "-C", str(owners_repo), "add", "-A"], check=True, capture_output=True
        )
        owner_env = {
            **env,
            "GIT_AUTHOR_NAME": "Wheel Author",
            "GIT_AUTHOR_EMAIL": "wheel@example.com",
            "GIT_COMMITTER_NAME": "Wheel Author",
            "GIT_COMMITTER_EMAIL": "wheel@example.com",
        }
        subprocess.run(
            ["git", "-C", str(owners_repo), "commit", "-m", "wheel fixture"],
            check=True, capture_output=True, env=owner_env,
        )
        owners_result = subprocess.run(
            [str(cli), "owners", str(owners_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not owners_result.stderr, owners_result.stderr
        owners_cli = json.loads(owners_result.stdout)
        assert owners_cli["available"] is True
        assert owners_cli["commits"] == 1
        assert owners_cli["files"][0]["path"] == "core.py"
        assert owners_cli["files"][0]["owners"][0]["name"] == "Wheel Author"

        affected_repo = Path(work) / "affected-fixture"
        affected_files = {
            "src/pkg/__init__.py": "",
            "src/pkg/leaf.py": "value = 1\n",
            "src/pkg/mid.py": "from .leaf import value\n",
            "src/pkg/test_leaf.py": "from .leaf import value\n",
        }
        for name, text in affected_files.items():
            file = affected_repo / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        affected = subprocess.run(
            [str(cli), "affected-tests", str(affected_repo), "src/pkg/leaf.py", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not affected.stderr, affected.stderr
        assert json.loads(affected.stdout) == {
            "root": str(affected_repo),
            "changed": [{
                "path": "src/pkg/leaf.py",
                "change": "M",
                "tests": [{"path": "src/pkg/test_leaf.py", "hops": 1}],
            }],
            "tests": ["src/pkg/test_leaf.py"],
            "unindexed": [],
        }
        affected_text = subprocess.run(
            [str(cli), "affected-tests", str(affected_repo), "src/pkg/leaf.py"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert "Tests to run (1):" in affected_text.stdout
        assert "Static import reach only" in affected_text.stdout
        affected_explain = subprocess.run(
            [str(cli), "affected-tests", str(affected_repo), "src/pkg/leaf.py", "--explain", "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not affected_explain.stderr, affected_explain.stderr
        assert json.loads(affected_explain.stdout)["changed"][0]["tests"] == [{
            "path": "src/pkg/test_leaf.py",
            "hops": 1,
            "witness": ["src/pkg/test_leaf.py", "src/pkg/leaf.py"],
        }]

        dataflow_repo = Path(work) / "dataflow-fixture"
        dataflow_repo.mkdir()
        (dataflow_repo / "models.py").write_text("class Config:\n    pass\n", encoding="utf-8")
        (dataflow_repo / "app.py").write_text(
            "from models import Config\n\n"
            "def load() -> Config:\n"
            "    return Config()\n\n"
            "def run(cfg: Config) -> None:\n"
            "    pass\n",
            encoding="utf-8",
        )
        dataflow_result = subprocess.run(
            [str(cli), "dataflow", str(dataflow_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not dataflow_result.stderr, dataflow_result.stderr
        assert json.loads(dataflow_result.stdout) == {
            "root": str(dataflow_repo),
            "classes": [{
                "class": "models.py:Config",
                "producers": ["app.py:load"],
                "consumers": ["app.py:run"],
            }],
        }
        dataflow_text = subprocess.run(
            [str(cli), "dataflow", str(dataflow_repo)],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert "models.py:Config" in dataflow_text.stdout
        assert "producers: app.py:load" in dataflow_text.stdout

        cycles_repo = Path(work) / "cycles-fixture"
        (cycles_repo / "src").mkdir(parents=True)
        (cycles_repo / "src" / "a.py").write_text("from .b import value\n", encoding="utf-8")
        (cycles_repo / "src" / "b.py").write_text("from .a import value\n", encoding="utf-8")

        testmap_repo = Path(work) / "testmap-fixture"
        (testmap_repo / "tests").mkdir(parents=True)
        (testmap_repo / "core.py").write_text(
            "def answer():\n    return 42\n", encoding="utf-8"
        )
        (testmap_repo / "orphan.py").write_text("value = 1\n", encoding="utf-8")
        (testmap_repo / "tests" / "test_core.py").write_text(
            "from core import answer\n", encoding="utf-8"
        )
        (testmap_repo / "tests" / "test_empty.py").write_text(
            "def test_nothing():\n    assert True\n", encoding="utf-8"
        )

        deadcode_repo = Path(work) / "deadcode-fixture"
        deadcode_repo.mkdir()
        (deadcode_repo / "main.py").write_text(
            "from alive import helper\n\nhelper()\n", encoding="utf-8"
        )
        (deadcode_repo / "alive.py").write_text(
            "def helper():\n    return 1\n", encoding="utf-8"
        )
        (deadcode_repo / "unused.py").write_text(
            "def orphan():\n    return 2\n\nclass Leftover:\n    pass\n",
            encoding="utf-8",
        )
        deadcode_result = subprocess.run(
            [str(cli), "dead-code", str(deadcode_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not deadcode_result.stderr, deadcode_result.stderr
        assert json.loads(deadcode_result.stdout) == {
            "root": str(deadcode_repo),
            "unreferenced": [
                {"path": "unused.py", "name": "orphan", "kind": "function", "line": 1, "end_line": 2},
                {"path": "unused.py", "name": "Leftover", "kind": "class", "line": 4, "end_line": 5},
            ],
            "counts": {
                "python_files": 3, "definitions": 3, "unreferenced": 2, "parse_errors": 0,
            },
            "parse_errors": [],
        }

        unusedimports_repo = Path(work) / "unusedimports-fixture"
        unusedimports_repo.mkdir()
        (unusedimports_repo / "app.py").write_text(
            "import os\nfrom pathlib import Path\nprint(os.name)\n", encoding="utf-8"
        )
        unusedimports_result = subprocess.run(
            [str(cli), "unused-imports", str(unusedimports_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not unusedimports_result.stderr, unusedimports_result.stderr
        assert json.loads(unusedimports_result.stdout) == {
            "root": str(unusedimports_repo),
            "unused": [{
                "path": "app.py", "name": "Path", "source": "from pathlib import Path",
                "kind": "from", "line": 2,
            }],
            "counts": {
                "python_files": 1, "imports": 2, "unused": 1,
                "skipped_files": 0, "parse_errors": 0,
            },
            "parse_errors": [],
        }

        exports_repo = Path(work) / "exports-fixture"
        exports_repo.mkdir()
        (exports_repo / "app.py").write_text(
            "value = 1\n__all__ = [\"value\", \"missing\"]\n", encoding="utf-8"
        )
        exports_result = subprocess.run(
            [str(cli), "check-exports", str(exports_repo), "--format", "json"],
            cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", check=True, timeout=20,
        )
        assert not exports_result.stderr, exports_result.stderr
        assert json.loads(exports_result.stdout) == {
            "root": str(exports_repo),
            "violations": [{"path": "app.py", "name": "missing", "line": 2}],
            "counts": {
                "python_files": 1, "modules_checked": 1, "violations": 1,
                "dynamic_all_skipped": 0, "parse_errors": 0,
            },
            "parse_errors": [],
            "notes": (
                "Static __all__ checks only; literal lists are inspected, dynamic __all__ "
                "expressions are skipped, and names bound at module scope including imports "
                "count as defined. Runtime star imports and dynamic getattr are not followed."
            ),
        }

        relative_repo = Path(work) / "relative-fixture"
        (relative_repo / "pkg").mkdir(parents=True)
        (relative_repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
        (relative_repo / "pkg" / "present.py").write_text("value = 1\n", encoding="utf-8")
        (relative_repo / "pkg" / "entry.py").write_text(
            "from .present import value\nfrom .missing import value\n", encoding="utf-8"
        )
        (relative_repo / "pkg" / "broken.py").write_text("def broken(:\n", encoding="utf-8")

        from fastapi.testclient import TestClient

        from repowiki.core.cache import Cache
        from repowiki.core.models import FileInfo, ProjectContext
        from repowiki.core.scanner import scan_directory
        from repowiki.core.wiki_builder import ModuleCard, Wiki
        from repowiki.server import app as app_module
        from repowiki.server.models import ProjectInfo

        project_context = ProjectContext(
            name="wheel-fixture",
            root=str(repo),
            files=[
                FileInfo(
                    path=name,
                    size=len(text),
                    language="python",
                    lines=len(text.splitlines()),
                    content=text,
                )
                for name, text in files.items()
            ],
        )
        app_module.Cache = lambda: Cache(Path(work) / "cache.db")
        cards_root = Path(work) / "cards-fixture"
        cards_root.mkdir()
        cards_project = ProjectContext(
            name="wheel-cards", root=str(cards_root), files=project_context.files
        )
        cards_wiki = Wiki(
            project_name="wheel-cards",
            cards=[
                ModuleCard(
                    name="service", purpose="service package", file_count=1,
                    page_id="modules/service",
                )
            ],
        )
        dataflow_context = ProjectContext(
            name="wheel-dataflow",
            root=str(dataflow_repo),
            files=scan_directory(str(dataflow_repo)),
        )
        cycles_context = ProjectContext(
            name="wheel-cycles",
            root=str(cycles_repo),
            files=scan_directory(str(cycles_repo)),
        )
        testmap_context = ProjectContext(
            name="wheel-testmap",
            root=str(testmap_repo),
            files=scan_directory(str(testmap_repo)),
        )
        deadcode_context = ProjectContext(
            name="wheel-deadcode",
            root=str(deadcode_repo),
            files=scan_directory(str(deadcode_repo)),
        )
        unusedimports_context = ProjectContext(
            name="wheel-unusedimports",
            root=str(unusedimports_repo),
            files=scan_directory(str(unusedimports_repo)),
        )
        exports_context = ProjectContext(
            name="wheel-exports",
            root=str(exports_repo),
            files=scan_directory(str(exports_repo)),
        )
        relative_context = ProjectContext(
            name="wheel-relative",
            root=str(relative_repo),
            files=scan_directory(str(relative_repo)),
        )
        inheritance_context = ProjectContext(
            name="wheel-inheritance",
            root=str(inheritance_repo),
            files=scan_directory(str(inheritance_repo)),
        )
        duplicates_context = ProjectContext(
            name="wheel-duplicates",
            root=str(duplicates_repo),
            files=scan_directory(str(duplicates_repo)),
        )
        coupling_context = ProjectContext(
            name="wheel-coupling",
            root=str(coupling_repo),
            files=scan_directory(str(coupling_repo)),
        )
        app_module._projects["wheel-fixture"] = {
            "info": ProjectInfo(id="wheel-fixture", name="wheel-fixture", status="done"),
            "wiki": None,
            "project": project_context,
            "progress": [],
        }
        app_module._projects["wheel-cards"] = {
            "info": ProjectInfo(id="wheel-cards", name="wheel-cards", status="done"),
            "wiki": cards_wiki,
            "project": cards_project,
            "progress": [],
        }
        app_module._projects["wheel-dataflow"] = {
            "info": ProjectInfo(id="wheel-dataflow", name="wheel-dataflow", status="done"),
            "wiki": None,
            "project": dataflow_context,
            "progress": [],
        }
        app_module._projects["wheel-cycles"] = {
            "info": ProjectInfo(id="wheel-cycles", name="wheel-cycles", status="done"),
            "wiki": None,
            "project": cycles_context,
            "progress": [],
        }
        app_module._projects["wheel-testmap"] = {
            "info": ProjectInfo(id="wheel-testmap", name="wheel-testmap", status="done"),
            "wiki": None,
            "project": testmap_context,
            "progress": [],
        }
        app_module._projects["wheel-deadcode"] = {
            "info": ProjectInfo(id="wheel-deadcode", name="wheel-deadcode", status="done"),
            "wiki": None,
            "project": deadcode_context,
            "progress": [],
        }
        app_module._projects["wheel-unusedimports"] = {
            "info": ProjectInfo(id="wheel-unusedimports", name="wheel-unusedimports", status="done"),
            "wiki": None,
            "project": unusedimports_context,
            "progress": [],
        }
        app_module._projects["wheel-exports"] = {
            "info": ProjectInfo(id="wheel-exports", name="wheel-exports", status="done"),
            "wiki": None,
            "project": exports_context,
            "progress": [],
        }
        app_module._projects["wheel-relative"] = {
            "info": ProjectInfo(id="wheel-relative", name="wheel-relative", status="done"),
            "wiki": None,
            "project": relative_context,
            "progress": [],
        }
        app_module._projects["wheel-inheritance"] = {
            "info": ProjectInfo(id="wheel-inheritance", name="wheel-inheritance", status="done"),
            "wiki": None,
            "project": inheritance_context,
            "progress": [],
        }
        app_module._projects["wheel-duplicates"] = {
            "info": ProjectInfo(id="wheel-duplicates", name="wheel-duplicates", status="done"),
            "wiki": None,
            "project": duplicates_context,
            "progress": [],
        }
        app_module._projects["wheel-coupling"] = {
            "info": ProjectInfo(id="wheel-coupling", name="wheel-coupling", status="done"),
            "wiki": None,
            "project": coupling_context,
            "progress": [],
        }
        with TestClient(app_module.create_app(static_dir=package / "server/static")) as client:
            calls_result = client.get(
                "/api/project/wheel-fixture/calls", params={"symbol": f"{middle}:evaluate"}
            )
            hotspots_api = client.get("/api/project/wheel-fixture/hotspots")
            cards_api = client.get("/api/project/wheel-cards/cards")
            affected_api = client.post(
                "/api/project/wheel-fixture/affected-tests",
                json={"files": [leaf], "explain": True},
            )
            dataflow_api = client.get("/api/project/wheel-dataflow/dataflow")
            cycles_api = client.get("/api/project/wheel-cycles/cycles")
            testmap_api = client.get("/api/project/wheel-testmap/testmap")
            deadcode_api = client.get("/api/project/wheel-deadcode/dead-code")
            unusedimports_api = client.get("/api/project/wheel-unusedimports/unused-imports")
            exports_api = client.get("/api/project/wheel-exports/exports")
            relative_api = client.get("/api/project/wheel-relative/relative-imports")
            inheritance_api = client.get("/api/project/wheel-inheritance/inheritance")
            complexity_api = client.get("/api/project/wheel-inheritance/complexity")
            duplicates_api = client.get("/api/project/wheel-duplicates/duplicates")
            coupling_api = client.get("/api/project/wheel-coupling/coupling")
        assert calls_result.status_code == 200
        assert calls_result.json() == {
            "symbol": f"{middle}:evaluate",
            "callers": [f"{middle}:wrapper"],
            "callees": [f"{leaf}:score"],
        }
        assert hotspots_api.status_code == 200
        assert hotspots_api.json() == {
            "root": "wheel-fixture", "commits": 0, "source": None, "available": False,
            "min_commits": 10, "entries": [],
        }
        assert cards_api.status_code == 200
        cards_payload = cards_api.json()
        assert cards_payload["project_name"] == "wheel-cards"
        assert cards_payload["cards"][0]["name"] == "service"
        assert cards_payload["hotspots"] == {
            "source": None, "commits": 0, "available": False, "min_commits": 10,
            "github_history_available": False,
        }
        assert affected_api.status_code == 200
        assert affected_api.json()["changed"] == [{
            "path": leaf,
            "change": "M",
            "tests": [],
        }]
        assert dataflow_api.status_code == 200
        assert dataflow_api.json() == {
            "root": "wheel-dataflow",
            "classes": [{
                "class": "models.py:Config",
                "producers": ["app.py:load"],
                "consumers": ["app.py:run"],
            }],
        }
        assert cycles_api.status_code == 200
        assert cycles_api.json() == {
            "root": "wheel-cycles",
            "cycles": [{
                "files": ["src/a.py", "src/b.py"],
                "witness": ["src/a.py", "src/b.py", "src/a.py"],
            }],
        }
        assert testmap_api.status_code == 200
        assert testmap_api.json() == {
            "root": "wheel-testmap",
            "sources": [{
                "path": "core.py",
                "tests": [{"path": "tests/test_core.py", "symbols": ["answer"]}],
            }],
            "untested_sources": ["orphan.py"],
            "unreferencing_tests": ["tests/test_empty.py"],
            "counts": {
                "test_files": 2, "reached_sources": 1,
                "untested_sources": 1, "unreferencing_tests": 1,
            },
        }
        assert deadcode_api.status_code == 200
        assert deadcode_api.json() == {
            "root": "wheel-deadcode",
            "unreferenced": [
                {"path": "unused.py", "name": "orphan", "kind": "function", "line": 1, "end_line": 2},
                {"path": "unused.py", "name": "Leftover", "kind": "class", "line": 4, "end_line": 5},
            ],
            "counts": {
                "python_files": 3, "definitions": 3, "unreferenced": 2, "parse_errors": 0,
            },
            "parse_errors": [],
        }
        assert unusedimports_api.status_code == 200
        assert unusedimports_api.json() == {
            "root": "wheel-unusedimports",
            "unused": [{
                "path": "app.py", "name": "Path", "source": "from pathlib import Path",
                "kind": "from", "line": 2,
            }],
            "counts": {
                "python_files": 1, "imports": 2, "unused": 1,
                "skipped_files": 0, "parse_errors": 0,
            },
            "parse_errors": [],
        }
        assert exports_api.status_code == 200
        assert exports_api.json() == {
            "root": "wheel-exports",
            "violations": [{"path": "app.py", "name": "missing", "line": 2}],
            "counts": {
                "python_files": 1, "modules_checked": 1, "violations": 1,
                "dynamic_all_skipped": 0, "parse_errors": 0,
            },
            "parse_errors": [],
            "notes": (
                "Static __all__ checks only; literal lists are inspected, dynamic __all__ "
                "expressions are skipped, and names bound at module scope including imports "
                "count as defined. Runtime star imports and dynamic getattr are not followed."
            ),
        }
        assert relative_api.status_code == 200
        assert relative_api.json() == {
            "root": "wheel-relative",
            "checked": 2,
            "unresolved": [{
                "path": "pkg/entry.py", "line": 2, "module": ".missing",
                "target": "pkg/missing", "reason": "not_found",
            }],
            "errors": [{"path": "pkg/broken.py", "line": 1, "error": "invalid Python syntax"}],
            "partial_coverage": "1 Python file(s) could not be parsed",
        }
        assert inheritance_api.status_code == 200
        inheritance_payload = inheritance_api.json()
        assert inheritance_payload["root"] == "wheel-inheritance"
        assert inheritance_payload["classes"] == [
            {
                "path": "pkg/base.py", "name": "Animal", "qualified_name": "Animal", "line": 1,
                "bases": [], "resolved_bases": [], "unresolved_bases": [],
            },
            {
                "path": "pkg/dog.py", "name": "Dog", "qualified_name": "Dog", "line": 3,
                "bases": ["Animal"], "resolved_bases": ["pkg/base.py:Animal"],
                "unresolved_bases": [],
            },
        ]
        assert inheritance_payload["counts"] == {
            "python_files": 2, "classes": 2, "resolved_bases": 1,
            "unresolved_bases": 0, "parse_errors": 0,
        }
        assert inheritance_payload["parse_errors"] == []
        assert complexity_api.status_code == 200
        complexity_payload = complexity_api.json()
        assert complexity_payload["root"] == "wheel-inheritance"
        assert complexity_payload["counts"]["functions"] == 1
        assert complexity_payload["counts"]["max_complexity"] == 2
        assert complexity_payload["functions"][0]["qualified_name"] == "classify"
        assert complexity_payload["functions"][0]["complexity"] == 2
        assert duplicates_api.status_code == 200
        duplicates_payload = duplicates_api.json()
        assert duplicates_payload["root"] == "wheel-duplicates"
        assert duplicates_payload["counts"]["duplicate_groups"] == 1
        assert duplicates_payload["groups"][0]["lines"] == 4
        assert duplicates_payload["groups"][0]["occurrences"][1]["qualified_name"] == "clean"
        assert coupling_api.status_code == 200
        coupling_payload = coupling_api.json()
        assert coupling_payload["root"] == "wheel-coupling"
        assert coupling_payload["counts"] == {"modules": 2, "files": 2, "inter_module_edges": 1}
        assert coupling_payload["modules"][0]["module"] == "api"
        assert coupling_payload["modules"][0]["imports"] == ["core"]
        assert coupling_payload["modules"][1]["imported_by"] == ["api"]
        app_module._projects.clear()
        static_ui_has_calls = any(
            "Call relations" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_calls
        static_ui_has_hotspots = any(
            "Change Hotspots" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_hotspots
        static_ui_has_affected_tests = any(
            "Affected Tests" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_affected_tests
        static_ui_has_dataflow = any(
            "Data Flow" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_dataflow
        static_ui_has_cycles = any(
            "Import Cycles" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_cycles
        static_ui_has_testmap = any(
            "Sources no test file imports" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_testmap
        static_ui_has_deadcode = any(
            "No unreferenced top-level Python definitions" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_deadcode
        static_ui_has_unusedimports = any(
            "No unused imports found in this scan." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_unusedimports
        static_ui_has_deadmodules = any(
            "No unimported regular Python modules found in this scan." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_deadmodules
        static_ui_has_exports = any(
            "No undefined __all__ exports found in this scan." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_exports
        static_ui_has_relativeimports = any(
            "No unresolved relative imports found in this scan." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_relativeimports
        static_ui_has_inheritance = any(
            "Resolving class bases..." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_inheritance
        static_ui_has_complexity = any(
            "Calculating function complexity..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "This scan has partial coverage" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_complexity
        static_ui_has_duplicates = any(
            "Comparing Python function bodies..." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_duplicates
        static_ui_has_coupling = any(
            "Calculating module coupling..." in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_coupling
        static_ui_has_owners = any(
            "File Owners" in asset.read_text(encoding="utf-8", errors="ignore")
            and "Top authors" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_owners
        static_ui_has_docstrings = any(
            "Checking docstring coverage..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Docstring Coverage" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_docstrings
        static_ui_has_annotations = any(
            "Checking type annotation coverage..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Type Coverage" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_annotations
        static_ui_has_exceptions = any(
            "Auditing Python exception handlers..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Exception Handlers" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_exceptions
        static_ui_has_todos = any(
            "Auditing Python TODO markers..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "TODO Markers" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_todos
        static_ui_has_secrets = any(
            "Scanning for hardcoded secret patterns..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Hardcoded Secrets" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_secrets
        static_ui_has_debuggers = any(
            "Scanning for leftover debugger entry points..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Debuggers" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_debuggers
        static_ui_has_mutable_defaults = any(
            "Scanning for mutable default arguments..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Mutable defaults" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_mutable_defaults
        static_ui_has_unsafe_calls = any(
            "Scanning for unsafe call candidates..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Unsafe calls" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_unsafe_calls
        static_ui_has_weak_hashes = any(
            "Scanning for weak hash candidates..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Weak hashes" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_weak_hashes
        static_ui_has_identity_comparisons = any(
            "Scanning for identity comparison candidates..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Identity comparisons" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_identity_comparisons
        static_ui_has_blocking_calls = any(
            "Scanning for blocking calls in async functions..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Blocking async calls" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_blocking_calls
        static_ui_has_call_cycles = any(
            "Finding static call cycles..." in asset.read_text(encoding="utf-8", errors="ignore")
            and "Call cycles" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_call_cycles
        static_ui_has_cards_github = any(
            "Local history is too thin for card hotspots" in asset.read_text(encoding="utf-8", errors="ignore")
            and "Use GitHub history" in asset.read_text(encoding="utf-8", errors="ignore")
            for asset in (package / "server/static/assets").glob("*.js")
        )
        assert static_ui_has_cards_github
    print(json.dumps({"traceExit": result.returncode, "impactExit": impact.returncode,
                      "acyclicCheckExit": acyclic.returncode, "cycleCheckExit": cyclic.returncode,
                      "importCheckExit": checked.returncode, "importRulesExit": rules_result.returncode,
                      "importViolationExit": violation.returncode,
                      "importPartialExit": incomplete.returncode, "graphExit": graph_result.returncode,
                      "hotspotsExit": hotspots_result.returncode,
                      "callersExit": callers_result.returncode,
                      "callersTransitiveExit": callers_transitive.returncode,
                      "calleesTransitiveExit": callees_transitive.returncode,
                      "callpathExit": callpath_result.returncode,
                      "callpathNoRouteExit": no_route.returncode, "symbolsExit": symbols_result.returncode,
                      "testmapExit": testmap_result.returncode,
                      "deadcodeExit": deadcode_result.returncode,
                      "unusedimportsExit": unusedimports_result.returncode,
                      "relativeCleanExit": relative_clean.returncode, "relativeBrokenExit": relative_broken.returncode,
                      "inheritanceExit": inheritance_result.returncode,
                      "complexityExit": complexity_result.returncode,
                      "complexityApiExit": complexity_api.status_code,
                      "staticUiHasComplexity": static_ui_has_complexity,
                      "duplicatesExit": duplicates_result.returncode,
                      "duplicatesApiExit": duplicates_api.status_code,
                      "staticUiHasDuplicates": static_ui_has_duplicates,
                      "couplingExit": coupling_result.returncode,
                      "couplingApiExit": coupling_api.status_code,
                      "staticUiHasCoupling": static_ui_has_coupling,
                      "staticUiHasOwners": static_ui_has_owners,
                      "docstringsExit": docstrings_result.returncode,
                      "docstringsCheckExit": docstrings_check.returncode,
                      "staticUiHasDocstrings": static_ui_has_docstrings,
                      "annotationsExit": annotations_result.returncode,
                      "annotationsCheckExit": annotations_check.returncode,
                      "staticUiHasAnnotations": static_ui_has_annotations,
                      "exceptionsExit": exceptions_result.returncode,
                      "staticUiHasExceptions": static_ui_has_exceptions,
                      "todosExit": todos_result.returncode,
                      "staticUiHasTodos": static_ui_has_todos,
                      "secretsExit": secrets_result.returncode,
                      "staticUiHasSecrets": static_ui_has_secrets,
                      "identityComparisonsExit": identity_result.returncode,
                      "identityComparisonsCheckExit": identity_check.returncode,
                      "staticUiHasIdentityComparisons": static_ui_has_identity_comparisons,
                      "blockingCallsExit": blocking_result.returncode,
                      "blockingCallsCheckExit": blocking_check.returncode,
                      "staticUiHasBlockingCalls": static_ui_has_blocking_calls,
                      "callsApiExit": calls_result.status_code, "staticUiHasCallRelations": static_ui_has_calls,
                      "hotspotsApiExit": hotspots_api.status_code, "staticUiHasHotspots": static_ui_has_hotspots,
                      "cardsApiExit": cards_api.status_code, "staticUiHasCardsGithub": static_ui_has_cards_github,
                      "affectedApiExit": affected_api.status_code,
                      "staticUiHasAffectedTests": static_ui_has_affected_tests,
                      "dataflowApiExit": dataflow_api.status_code,
                      "staticUiHasDataflow": static_ui_has_dataflow,
                      "cyclesApiExit": cycles_api.status_code,
                      "staticUiHasCycles": static_ui_has_cycles,
                      "testmapApiExit": testmap_api.status_code,
                      "staticUiHasTestMap": static_ui_has_testmap,
                      "deadcodeApiExit": deadcode_api.status_code,
                      "staticUiHasDeadCode": static_ui_has_deadcode,
                      "unusedimportsApiExit": unusedimports_api.status_code,
                      "staticUiHasUnusedImports": static_ui_has_unusedimports,
                      "staticUiHasDeadModules": static_ui_has_deadmodules,
                      "staticUiHasExports": static_ui_has_exports,
                      "relativeimportsApiExit": relative_api.status_code,
                      "inheritanceApiExit": inheritance_api.status_code,
                      "staticUiHasRelativeImports": static_ui_has_relativeimports,
                      "staticUiHasInheritance": static_ui_has_inheritance,
                      "dataflowExit": dataflow_result.returncode,
                      "dataflowTextExit": dataflow_text.returncode,
                      "version": repowiki.__version__, "wheelSha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
                      "packageRoot": str(package)}))


if __name__ == "__main__":
    import sys
    from pathlib import Path

    check_installed_trace(Path(sys.argv[1]))
