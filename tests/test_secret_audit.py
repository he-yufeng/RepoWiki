"""Static hardcoded-secret pattern audit, CLI output and check exit codes."""

import json

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory
from repowiki.core.secret_audit import build_secret_report, serialize_secrets


def _letters(length, start=65):
    return "".join(chr(start + index % 26) for index in range(length))


GITHUB_TOKEN = "ghp_" + _letters(36)
AWS_KEY = "AKIA" + _letters(16)
SLACK_TOKEN = "xoxb-" + _letters(12, start=97)
GOOGLE_KEY = "AIza" + _letters(35)
API_KEY = "sk-" + _letters(24, start=97)


def _write(repo, name, text):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _repo(tmp_path):
    _write(tmp_path, "pkg/__init__.py", "VALUE = 1\n")
    _write(
        tmp_path,
        "pkg/config.py",
        "password = 'hunter2supersecret'\n"
        "api_key = os.getenv('API_KEY')\n"
        "token = 'placeholder-token'\n"
        "client_secret: 's3cr3tvalue123'\n"
        f"github = '{GITHUB_TOKEN}'\n"
        f"aws = '{AWS_KEY}'\n",
    )
    _write(
        tmp_path,
        "scripts/deploy.js",
        f"const slack = '{SLACK_TOKEN}';\n"
        f"const google = '{GOOGLE_KEY}';\n"
        "const sample = 'your-api-key-here';\n",
    )
    _write(
        tmp_path,
        "pkg/key.txt",
        "-----BEGIN RSA PRIVATE KEY-----\nbody\n-----END RSA PRIVATE KEY-----\n",
    )
    _write(tmp_path, ".env", "PASSWORD=realsecretvalue123\n")
    _write(tmp_path, "pkg/clean.py", "def ok():\n    return 'password = example only'\n")
    return tmp_path


def _project(root):
    return ProjectContext(name="demo", root=str(root), files=scan_directory(str(root)))


def _payload(root):
    return serialize_secrets(build_secret_report(_project(root)), "demo")


def test_secret_report_finds_patterns_and_redacts_values(tmp_path):
    payload = _payload(_repo(tmp_path))

    assert payload["counts"]["files_scanned"] == 5
    assert payload["counts"]["findings"] == 7
    assert payload["counts"]["kinds"] == {
        "private-key": 1,
        "github-token": 1,
        "aws-access-key": 1,
        "slack-token": 1,
        "google-api-key": 1,
        "api-key": 0,
        "assigned-secret": 2,
    }
    assert payload["findings"] == [
        {"path": "pkg/config.py", "line": 1, "column": 1, "kind": "assigned-secret", "identifier": "password"},
        {"path": "pkg/config.py", "line": 4, "column": 1, "kind": "assigned-secret", "identifier": "client_secret"},
        {"path": "pkg/config.py", "line": 5, "column": 11, "kind": "github-token", "identifier": None},
        {"path": "pkg/config.py", "line": 6, "column": 8, "kind": "aws-access-key", "identifier": None},
        {"path": "pkg/key.txt", "line": 1, "column": 1, "kind": "private-key", "identifier": None},
        {"path": "scripts/deploy.js", "line": 1, "column": 16, "kind": "slack-token", "identifier": None},
        {"path": "scripts/deploy.js", "line": 2, "column": 17, "kind": "google-api-key", "identifier": None},
    ]
    serialized = json.dumps(payload)
    for secret in (GITHUB_TOKEN, AWS_KEY, SLACK_TOKEN, GOOGLE_KEY, "hunter2supersecret", "s3cr3tvalue123"):
        assert secret not in serialized
    assert "realsecretvalue123" not in serialized


def test_secret_assignment_dedupes_specific_token_pattern(tmp_path):
    repo = tmp_path / "dedupe"
    _write(repo, "app.py", f"api_key = '{API_KEY}'\n")
    payload = _payload(repo)
    assert payload["counts"]["findings"] == 1
    assert payload["findings"] == [
        {"path": "app.py", "line": 1, "column": 12, "kind": "api-key", "identifier": None}
    ]


def test_secret_cli_json_text_and_check_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    runner = CliRunner()

    json_result = runner.invoke(cli, ["secrets", str(repo), "--format", "json"])
    assert json_result.exit_code == 0, json_result.output
    payload = json.loads(json_result.stdout)
    assert payload["counts"]["findings"] == 7
    assert GITHUB_TOKEN not in json_result.stdout
    assert GITHUB_TOKEN not in json_result.stderr

    text_result = runner.invoke(cli, ["secrets", str(repo)])
    assert text_result.exit_code == 0, text_result.output
    assert "Secret candidates: 7 finding(s) across 5 scanned file(s)" in text_result.stdout
    assert "pkg/key.txt:1:1  [private-key]" in text_result.stdout
    assert "pkg/config.py:1:1  [assigned-secret]  password" in text_result.stdout
    assert "pkg/config.py:4:1  [assigned-secret]  client_secret" in text_result.stdout
    assert "pkg/config.py:5:11  [github-token]" in text_result.stdout
    assert "pkg/config.py:6:8  [aws-access-key]" in text_result.stdout
    assert "scripts/deploy.js:1:16  [slack-token]" in text_result.stdout
    assert GITHUB_TOKEN not in text_result.stdout
    assert "hunter2supersecret" not in text_result.stdout

    checked = runner.invoke(cli, ["secrets", str(repo), "--check"])
    assert checked.exit_code == 1
    assert "Secret candidates" in checked.stdout

    clean = tmp_path / "clean"
    _write(clean, "app.py", "def ok():\n    return 'password = example only'\n")
    clean_check = runner.invoke(cli, ["secrets", str(clean), "--check"])
    assert clean_check.exit_code == 0
    assert "No hardcoded secret patterns found" in clean_check.stdout


def test_secret_cli_check_reports_partial_coverage(tmp_path):
    repo = tmp_path / "partial"
    _write(repo, "small.py", "value = 1\n")
    _write(repo, "big.py", "x" * (200 * 1024 + 1))
    runner = CliRunner()

    result = runner.invoke(cli, ["secrets", str(repo), "--check", "--format", "json"])
    assert result.exit_code == 2
    assert "Partial coverage:" in result.stderr
    payload = json.loads(result.stdout)
    assert payload["counts"]["findings"] == 0
    assert "oversized" in payload["partial_coverage"]

    missing = runner.invoke(cli, ["secrets", str(tmp_path / "missing")])
    assert missing.exit_code == 2
