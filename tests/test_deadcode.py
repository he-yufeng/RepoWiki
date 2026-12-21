"""Static dead-code candidate reporting for top-level Python definitions."""

from repowiki.core.deadcode import build_dead_code_report, serialize_dead_code
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_dead_code_reports_only_unreferenced_top_level_definitions(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "module.py").write_text(
        '__all__ = ["exported"]\n'
        "\n"
        "def exported():\n"
        "    return 1\n"
        "\n"
        "def called():\n"
        "    return 2\n"
        "\n"
        "def recursive_only(n):\n"
        "    return recursive_only(n - 1) if n else 0\n"
        "\n"
        "class UsedClass:\n"
        "    pass\n"
        "\n"
        "class UnusedClass:\n"
        "    pass\n"
        "\n"
        "@register\n"
        "def decorated():\n"
        "    pass\n"
        "\n"
        "def __getattr__(name):\n"
        "    return name\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "consumer.py").write_text(
        "from module import called, UsedClass\n"
        "\n"
        "def drive():\n"
        "    called()\n"
        "    return UsedClass()\n"
        "\n"
        "drive()\n",
        encoding="utf-8",
    )

    report = build_dead_code_report(_project(tmp_path))

    assert report.python_files == 2
    assert [(item.path, item.name) for item in report.definitions] == [
        ("src/consumer.py", "drive"),
        ("src/module.py", "exported"),
        ("src/module.py", "called"),
        ("src/module.py", "recursive_only"),
        ("src/module.py", "UsedClass"),
        ("src/module.py", "UnusedClass"),
        ("src/module.py", "decorated"),
    ]
    assert serialize_dead_code(report, str(tmp_path)) == {
        "root": str(tmp_path),
        "unreferenced": [
            {
                "path": "src/module.py", "name": "recursive_only", "kind": "function",
                "line": 9, "end_line": 10,
            },
            {
                "path": "src/module.py", "name": "UnusedClass", "kind": "class",
                "line": 15, "end_line": 16,
            },
        ],
        "counts": {
            "python_files": 2,
            "definitions": 7,
            "unreferenced": 2,
            "parse_errors": 0,
        },
        "parse_errors": [],
    }


def test_dead_code_counts_imports_annotations_attributes_and_test_uses(tmp_path):
    (tmp_path / "module.py").write_text(
        "def imported_as():\n"
        "    return 1\n"
        "\n"
        "class Client:\n"
        "    pass\n"
        "\n"
        "def via_attribute():\n"
        "    return 2\n"
        "\n"
        "def tested_only():\n"
        "    return 3\n"
        "\n"
        "def truly_unused():\n"
        "    return 4\n",
        encoding="utf-8",
    )
    (tmp_path / "consumer.py").write_text(
        "import module\n"
        "from module import imported_as as alias\n"
        "\n"
        "def use(client: module.Client):\n"
        "    alias()\n"
        "    return module.via_attribute()\n"
        "\n"
        "use(None)\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_module.py").write_text(
        "from module import tested_only\n"
        "\n"
        "def test_runner_helper():\n"
        "    assert tested_only() == 3\n",
        encoding="utf-8",
    )

    report = build_dead_code_report(_project(tmp_path))

    assert [(item.path, item.name) for item in report.unreferenced] == [
        ("module.py", "truly_unused"),
    ]
    assert all(item.path != "tests/test_module.py" for item in report.definitions)


def test_dead_code_surfaces_parse_errors_and_keeps_other_files(tmp_path):
    (tmp_path / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
    (tmp_path / "ok.py").write_text("def orphan():\n    pass\n", encoding="utf-8")

    report = build_dead_code_report(_project(tmp_path))
    payload = serialize_dead_code(report, str(tmp_path))

    assert [item["name"] for item in payload["unreferenced"]] == ["orphan"]
    assert payload["counts"] == {
        "python_files": 2,
        "definitions": 1,
        "unreferenced": 1,
        "parse_errors": 1,
    }
    assert payload["parse_errors"][0]["path"] == "broken.py"
    assert "invalid syntax" in payload["parse_errors"][0]["error"]
