"""Static environment-variable reads in Python and JS/TS source."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.envvars import (
    build_env_vars_report,
    read_declared_file,
    serialize_env_vars,
)
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _repo(tmp_path):
    _write(
        tmp_path,
        "app.py",
        "import os\n"
        "from os import getenv as get_value\n"
        "from os import environ as environ_map\n"
        "\n"
        'BASE = os.getenv("BASE_URL")\n'
        'KEY = os.environ.get("API_KEY")\n'
        'SECRET = os.environ["SECRET"]\n'
        'MODE = environ_map.setdefault("MODE", "dev")\n'
        'ALIAS = get_value("ALIASED")\n'
        "dynamic = os.getenv(name)\n"
        "other = os.getenv()\n",
    )
    _write(
        tmp_path,
        "web/client.ts",
        "const base = process.env.BASE_URL;\n"
        "const token = process.env[\"VITE_TOKEN\"];\n"
        "const mode = import.meta.env.VITE_MODE;\n",
    )
    return tmp_path


def test_env_vars_groups_python_and_js_reads_with_counts(tmp_path):
    payload = serialize_env_vars(build_env_vars_report(_project(_repo(tmp_path))), str(tmp_path))

    names = [entry["name"] for entry in payload["variables"]]
    assert names == [
        "ALIASED", "API_KEY", "BASE_URL", "MODE", "SECRET", "VITE_MODE", "VITE_TOKEN",
    ]
    assert payload["counts"] == {
        "python_files": 1,
        "js_files": 1,
        "variables": 7,
        "usages": 8,
        "dynamic_reads": 2,
        "parse_errors": 0,
    }
    base_url = next(entry for entry in payload["variables"] if entry["name"] == "BASE_URL")
    assert base_url["files"] == ["app.py", "web/client.ts"]
    assert [(item["path"], item["line"], item["language"]) for item in base_url["usages"]] == [
        ("app.py", 5, "python"),
        ("web/client.ts", 1, "typescript"),
    ]
    assert base_url["usages"][0]["source"] == 'os.getenv("BASE_URL")'
    assert base_url["usages"][1]["source"] == "const base = process.env.BASE_URL;"
    assert payload["variables"][0]["usages"][0]["source"] == 'get_value("ALIASED")'


def test_env_vars_reports_parse_errors_and_dynamic_reads(tmp_path):
    _write(tmp_path, "broken.py", "def broken(:\n")
    _write(tmp_path, "clean.py", 'import os\nVALUE = os.environ.pop("TARGET")\n')

    report = build_env_vars_report(_project(tmp_path))
    payload = serialize_env_vars(report, str(tmp_path))

    assert [entry["name"] for entry in payload["variables"]] == ["TARGET"]
    assert payload["parse_errors"][0]["path"] == "broken.py"
    assert payload["parse_errors"][0]["error"]
    assert payload["counts"]["parse_errors"] == 1
    assert report.partial is True


def test_dotenv_and_name_lists_parse_for_declared_comparison(tmp_path):
    _write(tmp_path, "app.py", 'import os\nA = os.getenv("API_KEY")\nB = os.getenv("MISSING_VAR")\n')
    declared = tmp_path / "env.example"
    declared.write_text(
        "# comment\n"
        "API_KEY=secret\n"
        "export OTHER=value\n"
        "PLAIN_NAME\n"
        "not a valid line!\n"
        "9BAD=1\n",
        encoding="utf-8",
    )
    assert read_declared_file(str(declared)) == {"API_KEY", "OTHER", "PLAIN_NAME"}

    report = build_env_vars_report(_project(tmp_path))
    payload = serialize_env_vars(report, str(tmp_path), declared=read_declared_file(str(declared)))
    assert payload["undeclared"] == ["MISSING_VAR"]
    assert payload["counts"]["declared"] == 3 and payload["counts"]["undeclared"] == 1


def test_env_vars_cli_text_json_and_check_exit_codes(tmp_path):
    _write(tmp_path, "app.py", 'import os\nA = os.getenv("API_KEY")\nB = os.getenv("MISSING")\n')
    declared = tmp_path / "env.example"
    declared.write_text("API_KEY=1\n", encoding="utf-8")
    runner = CliRunner()

    result = runner.invoke(cli, ["env-vars", str(tmp_path), "--format", "json"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.stdout)
    assert [entry["name"] for entry in payload["variables"]] == ["API_KEY", "MISSING"]
    assert "undeclared" not in payload

    text = runner.invoke(cli, ["env-vars", str(tmp_path)])
    assert text.exit_code == 0 and text.stderr == ""
    assert "2 environment variable(s) read across 2 usage(s)" in text.stdout
    assert "  API_KEY\n    app.py:2  [python] os.getenv(\"API_KEY\")" in text.stdout
    assert "Static literal reads only" in text.stdout

    checked = runner.invoke(cli, ["env-vars", str(tmp_path), "--declared", str(declared), "--check"])
    assert checked.exit_code == 1, checked.output
    assert "Undeclared: MISSING" in checked.stdout

    declared.write_text("API_KEY=1\nMISSING=2\n", encoding="utf-8")
    clean = runner.invoke(cli, ["env-vars", str(tmp_path), "--declared", str(declared), "--check"])
    assert clean.exit_code == 0, clean.output
    assert "All 2 read variable(s) are declared." in clean.stdout

    missing_declared = runner.invoke(cli, ["env-vars", str(tmp_path), "--check"])
    assert missing_declared.exit_code == 2
    assert "--check requires --declared" in missing_declared.stderr


def test_env_vars_check_marks_partial_coverage_exit_two(tmp_path):
    _write(tmp_path, "app.py", 'import os\nos.getenv("API_KEY")\n')
    (tmp_path / "binary.py").write_bytes(b"\x00\x7f\x01" * 16)
    declared = tmp_path / "env.example"
    declared.write_text("API_KEY=1\n", encoding="utf-8")
    result = CliRunner().invoke(
        cli, ["env-vars", str(tmp_path), "--declared", str(declared), "--check", "--format", "json"]
    )
    assert result.exit_code == 2, result.output
    assert "Partial coverage:" in result.stderr
    payload = json.loads(result.stdout)
    assert payload["undeclared"] == []
    assert "binary" in payload["partial_coverage"]
