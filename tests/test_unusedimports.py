"""Static unused-import candidates with conservative skip rules."""

from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.unusedimports import build_unused_import_report, serialize_unused_imports


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def test_unused_imports_track_bindings_aliases_exports_and_forward_refs(tmp_path):
    (tmp_path / "module.py").write_text(
        "from __future__ import annotations\n"
        "import os\n"
        "import json as js\n"
        "import package.submodule\n"
        "from pathlib import Path\n"
        "from typing import Optional as Opt\n"
        "from collections import defaultdict\n"
        '__all__ = ["Path"]\n'
        "def use(value: \"Opt[str]\") -> str:\n"
        "    return js.dumps(package.submodule.CONST) + os.sep\n",
        encoding="utf-8",
    )
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text(
        "from . import sibling\n", encoding="utf-8"
    )
    (tmp_path / "optional.py").write_text(
        "try:\n"
        "    import yaml\n"
        "except ImportError:\n"
        "    yaml = None\n",
        encoding="utf-8",
    )
    (tmp_path / "star.py").write_text(
        "from somewhere import *\nfrom other import unused\n", encoding="utf-8"
    )

    report = build_unused_import_report(_project(tmp_path))

    assert report.python_files == 4
    assert report.imports == 6
    assert [entry.name for entry in report.unused] == ["defaultdict"]
    assert serialize_unused_imports(report, str(tmp_path)) == {
        "root": str(tmp_path),
        "unused": [
            {
                "path": "module.py",
                "name": "defaultdict",
                "source": "from collections import defaultdict",
                "kind": "from",
                "line": 7,
            },
        ],
        "counts": {
            "python_files": 4,
            "imports": 6,
            "unused": 1,
            "skipped_files": 2,
            "parse_errors": 0,
        },
        "parse_errors": [],
    }


def test_unused_imports_count_actual_name_loads_not_unrelated_attributes(tmp_path):
    (tmp_path / "consumer.py").write_text(
        "import pkg.tools\n"
        "from models import Client\n"
        "from unused import leftover\n"
        "def run(client: Client):\n"
        "    return pkg.tools.build(client)\n"
        "other.Client\n",
        encoding="utf-8",
    )
    (tmp_path / "docs.py").write_text(
        "import textwrap\n"
        '"""The textwrap name in a string annotation or docstring is a conservative use."""\n',
        encoding="utf-8",
    )
    (tmp_path / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    report = build_unused_import_report(_project(tmp_path))
    payload = serialize_unused_imports(report, str(tmp_path))

    assert [(entry["path"], entry["name"]) for entry in payload["unused"]] == [
        ("consumer.py", "leftover"),
    ]
    assert payload["counts"] == {
        "python_files": 3,
        "imports": 4,
        "unused": 1,
        "skipped_files": 0,
        "parse_errors": 1,
    }
    assert payload["parse_errors"][0]["path"] == "broken.py"
