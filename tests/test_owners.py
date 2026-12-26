"""Owners command: git commit authors per scanned file."""

import json
import os
import subprocess

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.owners import build_owners_report, serialize_owners
from repowiki.core.scanner import scan_directory


def _commit(root, message, author, date=None):
    subprocess.run(
        ["git", "-C", str(root), "add", "-A"], check=True, capture_output=True
    )
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": author,
        "GIT_AUTHOR_EMAIL": f"{author.lower()}@example.com",
        "GIT_COMMITTER_NAME": author,
        "GIT_COMMITTER_EMAIL": f"{author.lower()}@example.com",
    }
    if date is not None:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    subprocess.run(
        ["git", "-C", str(root), "commit", "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )


def _make_repo(tmp_path):
    subprocess.run(
        ["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True
    )
    (tmp_path / "core.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("from core import value\n", encoding="utf-8")
    (tmp_path / "logo.bin").write_bytes(b"\x00\x01")
    _commit(tmp_path, "base", "Alice", "2020-01-01T10:00:00Z")

    (tmp_path / "core.py").write_text("value = 1\nmore = 2\n", encoding="utf-8")
    _commit(tmp_path, "bob one", "Bob", "2020-02-01T10:00:00Z")

    (tmp_path / "core.py").write_text("value = 1\nmore = 2\nextra = 3\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("from core import value\nrun = 1\n", encoding="utf-8")
    _commit(tmp_path, "alice two", "Alice", "2020-03-01T10:00:00Z")

    (tmp_path / "core.py").write_text("value = 1\nmore = 2\nextra = 3\nold = 4\n", encoding="utf-8")
    _commit(tmp_path, "bob old", "Bob", "2019-05-01T10:00:00Z")


def test_counts_file_and_author_commits(tmp_path):
    _make_repo(tmp_path)
    files = scan_directory(str(tmp_path))

    report = build_owners_report(
        str(tmp_path), paths=[f.path for f in files], limit=10, per_file=5
    )

    assert report.available and report.commits == 4
    assert [entry.path for entry in report.files] == ["core.py", "app.py"]
    core, app = report.files
    assert core.commits == 4
    assert [(owner.name, owner.commits) for owner in core.owners] == [
        ("Alice", 2),
        ("Bob", 2),
    ]
    assert app.commits == 2
    assert [(owner.name, owner.commits) for owner in app.owners] == [("Alice", 2)]
    assert [(owner.name, owner.commits) for owner in report.authors] == [
        ("Alice", 2),
        ("Bob", 2),
    ]
    payload = serialize_owners(report)
    assert payload["files"][0]["owners"] == [
        {"name": "Alice", "commits": 2, "share": 0.5},
        {"name": "Bob", "commits": 2, "share": 0.5},
    ]
    assert payload["authors"] == [
        {"name": "Alice", "commits": 2},
        {"name": "Bob", "commits": 2},
    ]


def test_paths_filter_and_caps_keep_the_ranking_small(tmp_path):
    _make_repo(tmp_path)

    filtered = build_owners_report(
        str(tmp_path), paths=["core.py"], limit=1, per_file=1
    )
    assert [entry.path for entry in filtered.files] == ["core.py"]
    assert [(owner.name, owner.commits) for owner in filtered.files[0].owners] == [
        ("Alice", 2)
    ]
    assert len(filtered.authors) == 1


def test_since_window_excludes_older_commits(tmp_path):
    _make_repo(tmp_path)
    files = scan_directory(str(tmp_path))

    report = build_owners_report(
        str(tmp_path),
        paths=[f.path for f in files],
        since="2020-01-01T00:00:00Z",
        limit=10,
        per_file=5,
    )

    assert report.commits == 3
    core = report.files[0]
    assert core.commits == 3
    assert [(owner.name, owner.commits) for owner in core.owners] == [
        ("Alice", 2),
        ("Bob", 1),
    ]
    assert serialize_owners(report)["since"] == "2020-01-01T00:00:00Z"


def test_no_usable_history_is_explicit(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "app.py").write_text("value = 1\n", encoding="utf-8")

    report = build_owners_report(str(plain))
    assert not report.available and report.commits == 0
    assert report.files == [] and report.authors == []
    assert serialize_owners(report) == {
        "root": str(plain),
        "commits": 0,
        "available": False,
        "authors": [],
        "files": [],
    }


def test_cli_json_text_and_usage_errors(tmp_path):
    _make_repo(tmp_path)

    result = CliRunner().invoke(
        cli, ["owners", str(tmp_path), "--format", "json", "--limit", "1", "--per-file", "1"]
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["available"] is True and payload["commits"] == 4
    assert len(payload["files"]) == 1 and payload["files"][0]["path"] == "core.py"
    assert payload["files"][0]["owners"] == [
        {"name": "Alice", "commits": 2, "share": 0.5}
    ]

    text = CliRunner().invoke(cli, ["owners", str(tmp_path)])
    assert text.exit_code == 0, text.output
    assert "2 file(s) across 4 commit(s)" in text.output
    assert "Alice (2)" in text.output

    bad_since = CliRunner().invoke(cli, ["owners", str(tmp_path), "--since", "nonsense"])
    assert bad_since.exit_code == 2
    assert "invalid --since value" in bad_since.output

    no_history = tmp_path / "plain"
    no_history.mkdir()
    (no_history / "app.py").write_text("value = 1\n", encoding="utf-8")
    missing = CliRunner().invoke(cli, ["owners", str(no_history)])
    assert missing.exit_code == 0
    assert "No usable local git history" in missing.output
