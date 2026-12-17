"""hotspots command: churn weighted by direct import blast radius."""

import json
import os
import subprocess
from datetime import datetime, timezone

import pytest
from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.churn import MIN_CHURN_COMMITS
from repowiki.core.graph import DependencyGraph
from repowiki.core.hotspots import build_hotspot_report, normalize_since
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _git(root, *args, env=None):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, env=env)


def _commit(root, message, date=None):
    _git(root, "add", "-A")
    env = None
    if date is not None:
        env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    _git(root, "commit", "-m", message, env=env)


def _make_repo(tmp_path, rounds=11):
    subprocess.run(
        ["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True
    )
    _git(tmp_path, "config", "user.email", "t@t.t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "core").mkdir()
    (tmp_path / "assets").mkdir()
    (tmp_path / "core" / "engine.py").write_text(
        "from .store import save\n\ndef run(): ...\n"
    )
    (tmp_path / "core" / "store.py").write_text(
        "from .cache import warm\n\ndef save(): ...\n"
    )
    (tmp_path / "core" / "cache.py").write_text("def warm(): ...\n")
    (tmp_path / "notes.py").write_text("# orphan\n")
    (tmp_path / "README.md").write_text("# demo\n")
    (tmp_path / "assets" / "logo.bin").write_bytes(b"\x00\x01")
    _commit(tmp_path, "base")

    for i in range(rounds):
        with (tmp_path / "core" / "store.py").open("a") as fh:
            fh.write(f"# touch {i}\n")
        if i % 2 == 0:
            with (tmp_path / "core" / "cache.py").open("a") as fh:
                fh.write(f"# touch {i}\n")
        else:
            with (tmp_path / "notes.py").open("a") as fh:
                fh.write(f"# touch {i}\n")
        with (tmp_path / "README.md").open("a") as fh:
            fh.write(f"touch {i}\n")
        with (tmp_path / "assets" / "logo.bin").open("ab") as fh:
            fh.write(b"\x00")
        _commit(tmp_path, f"touch {i}")


def _report(tmp_path, limit=20):
    files = scan_directory(str(tmp_path))
    graph = DependencyGraph.build_from_project(
        ProjectContext(name=str(tmp_path), root=str(tmp_path), files=files)
    )
    return build_hotspot_report(str(tmp_path), graph, limit=limit)


def test_rank_weights_churn_by_direct_importers(tmp_path):
    _make_repo(tmp_path)

    report = _report(tmp_path)

    assert report.available
    assert report.commits == MIN_CHURN_COMMITS + 2
    top = report.entries[0]
    assert (top.path, top.touches, top.importers, top.score) == ("core/store.py", 12, 1, 24)
    paths = [entry.path for entry in report.entries]
    # Unsupported files never pad the ranking.
    assert "assets/logo.bin" not in paths
    cache = next(entry for entry in report.entries if entry.path == "core/cache.py")
    assert cache.importers == 1
    notes = next(entry for entry in report.entries if entry.path == "notes.py")
    assert notes.importers == 0


def test_limit_keeps_the_highest_scores(tmp_path):
    _make_repo(tmp_path)

    report = _report(tmp_path, limit=2)

    assert [entry.path for entry in report.entries] == ["core/store.py", "core/cache.py"]


def test_thin_history_reports_unavailable(tmp_path):
    _make_repo(tmp_path, rounds=2)

    report = _report(tmp_path)

    assert not report.available
    assert report.commits < MIN_CHURN_COMMITS
    assert report.entries == []


def test_cli_json_emits_the_ranking(tmp_path):
    _make_repo(tmp_path)

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["available"] is True
    assert payload["commits"] == 12
    assert payload["entries"][0]["path"] == "core/store.py"
    assert payload["entries"][0]["score"] == 24


def test_cli_text_explains_thin_history(tmp_path):
    _make_repo(tmp_path, rounds=2)

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "too thin" in result.output


def _scan(tmp_path):
    files = scan_directory(str(tmp_path))
    return DependencyGraph.build_from_project(
        ProjectContext(name=str(tmp_path), root=str(tmp_path), files=files)
    )


def test_github_fallback_ranks_top_files_when_local_history_is_thin(tmp_path, monkeypatch):
    _make_repo(tmp_path, rounds=2)
    calls = []

    def fake_counts(owner, repo, paths, **kwargs):
        calls.append((owner, repo, list(paths)))
        return {"core/cache.py": 5, "core/store.py": 20, "core/engine.py": 2, "notes.py": 1}

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)

    report = build_hotspot_report(
        str(tmp_path), _scan(tmp_path), github_repo=("acme", "repo")
    )

    assert calls == [
        ("acme", "repo", ["core/cache.py", "core/store.py", "README.md", "core/engine.py", "notes.py"])
    ]
    assert report.available and report.source == "github"
    assert report.queried_files == 5
    assert [entry.path for entry in report.entries] == [
        "core/store.py", "core/cache.py", "core/engine.py", "notes.py"
    ]
    assert report.entries[0].score == 40


def test_github_fallback_is_capped_at_ten_files(tmp_path, monkeypatch):
    _make_repo(tmp_path, rounds=2)
    for i in range(8):
        (tmp_path / f"mod{i}.py").write_text("def f(): ...\n", encoding="utf-8")
    seen = []

    def fake_counts(owner, repo, paths, **kwargs):
        seen.extend(paths)
        return {path: 1 for path in paths}

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)

    report = build_hotspot_report(
        str(tmp_path), _scan(tmp_path), github_repo=("acme", "repo")
    )

    assert len(seen) == 10 and report.queried_files == 10
    assert "notes.py" not in seen


def test_github_fallback_failure_keeps_thin_history(tmp_path, monkeypatch):
    _make_repo(tmp_path, rounds=2)
    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", lambda *a, **k: None)

    report = build_hotspot_report(
        str(tmp_path), _scan(tmp_path), github_repo=("acme", "repo")
    )

    assert not report.available and report.source is None and report.entries == []


def test_local_history_does_not_call_github(tmp_path, monkeypatch):
    _make_repo(tmp_path)

    def fail(*args, **kwargs):
        raise AssertionError("GitHub history must not be requested")

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fail)

    report = build_hotspot_report(
        str(tmp_path), _scan(tmp_path), github_repo=("acme", "repo")
    )

    assert report.available and report.source == "local"


def test_cli_github_history_reports_the_source(tmp_path, monkeypatch):
    _make_repo(tmp_path, rounds=2)
    monkeypatch.setattr("repowiki.cli._github_origin", lambda repo: ("acme", "repo"))
    monkeypatch.setattr(
        "repowiki.core.hotspots.file_commit_counts",
        lambda owner, repo, paths, **kwargs: {"core/store.py": 20, "core/cache.py": 5},
    )

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--github-history", "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["source"] == "github" and payload["queried_files"] == 5
    assert payload["entries"][0] == {
        "path": "core/store.py", "touches": 20, "importers": 1, "score": 40
    }


def test_cli_github_history_without_an_origin_keeps_thin_history(tmp_path):
    _make_repo(tmp_path, rounds=2)

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--github-history"])

    assert result.exit_code == 0, result.output
    assert "too thin" in result.output and "No GitHub origin" in result.output


def test_github_origin_reads_https_and_ssh_remotes(tmp_path):
    from repowiki.cli import _github_origin

    _make_repo(tmp_path)
    assert _github_origin(str(tmp_path)) is None

    _git(tmp_path, "remote", "add", "origin", "git@github.com:acme/repo.git")
    assert _github_origin(str(tmp_path)) == ("acme", "repo")

    _git(tmp_path, "remote", "set-url", "origin", "https://github.com/acme/repo.git")
    assert _github_origin(str(tmp_path)) == ("acme", "repo")

    _git(tmp_path, "remote", "set-url", "origin", "https://gitlab.com/acme/repo.git")
    assert _github_origin(str(tmp_path)) is None


def _make_window_repo(tmp_path):
    subprocess.run(
        ["git", "init", "-b", "main", str(tmp_path)], check=True, capture_output=True
    )
    _git(tmp_path, "config", "user.email", "t@t.t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "engine.py").write_text(
        "from .store import save\n\ndef run(): ...\n"
    )
    (tmp_path / "core" / "store.py").write_text(
        "from .cache import warm\n\ndef save(): ...\n"
    )
    (tmp_path / "core" / "cache.py").write_text("def warm(): ...\n")
    _commit(tmp_path, "base", date="2024-01-01T00:00:00Z")
    for i in range(12):
        with (tmp_path / "core" / "store.py").open("a") as fh:
            fh.write(f"# old {i}\n")
        _commit(tmp_path, f"old {i}", date=f"2024-01-{i + 2:02d}T00:00:00Z")
    for i in range(10):
        with (tmp_path / "core" / "cache.py").open("a") as fh:
            fh.write(f"# new {i}\n")
        _commit(tmp_path, f"new {i}", date=f"2026-12-{i + 2:02d}T12:00:00Z")


def test_since_accepts_dates_windows_and_normalized_timestamps():
    now = datetime(2026, 12, 18, 12, 30, tzinfo=timezone.utc)
    assert normalize_since("2026-12-01") == "2026-12-01T00:00:00Z"
    assert normalize_since("30d", now=now) == "2026-11-18T12:30:00Z"
    assert normalize_since("2026-12-01T00:00:00Z") == "2026-12-01T00:00:00Z"


@pytest.mark.parametrize(
    "value", ["", "0d", "-7d", "7", "2026-02-30", "2026-12-01T00:00:00", "yesterday"]
)
def test_since_rejects_unsupported_values(value):
    with pytest.raises(ValueError):
        normalize_since(value)


def test_since_limits_local_hotspots_to_the_window(tmp_path):
    _make_window_repo(tmp_path)

    full = _report(tmp_path)
    windowed = build_hotspot_report(str(tmp_path), _scan(tmp_path), since="2026-12-01")

    assert full.commits == 23
    assert full.entries[0].path == "core/store.py"
    assert windowed.since == "2026-12-01T00:00:00Z"
    assert windowed.commits == 10
    assert [entry.path for entry in windowed.entries] == ["core/cache.py"]
    assert windowed.entries[0].touches == 10


def test_cli_since_reports_window_in_json_and_text(tmp_path):
    _make_window_repo(tmp_path)

    as_json = CliRunner().invoke(
        cli, ["hotspots", str(tmp_path), "--since", "2026-12-01", "--format", "json"]
    )
    assert as_json.exit_code == 0, as_json.output
    payload = json.loads(as_json.output)
    assert payload["since"] == "2026-12-01T00:00:00Z"
    assert payload["commits"] == 10
    assert payload["entries"] == [
        {"path": "core/cache.py", "touches": 10, "importers": 1, "score": 20}
    ]

    as_text = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--since", "2026-12-01"])
    assert as_text.exit_code == 0, as_text.output
    assert "since 2026-12-01T00:00:00Z" in as_text.output


def test_cli_without_since_keeps_existing_json_shape(tmp_path):
    _make_window_repo(tmp_path)

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--format", "json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert "since" not in payload
    assert payload["commits"] == 23


def test_cli_since_invalid_value_exits_two(tmp_path):
    _make_window_repo(tmp_path)

    result = CliRunner().invoke(cli, ["hotspots", str(tmp_path), "--since", "0d"])

    assert result.exit_code == 2
    assert "--since" in result.output


def test_cli_since_thin_window_explains_the_window(tmp_path):
    _make_repo(tmp_path, rounds=2)

    result = CliRunner().invoke(
        cli, ["hotspots", str(tmp_path), "--since", "2099-01-01"]
    )

    assert result.exit_code == 0, result.output
    assert "0 commits" in result.output and "since 2099-01-01T00:00:00Z" in result.output


def test_github_fallback_passes_since_and_reports_it(tmp_path, monkeypatch):
    _make_repo(tmp_path, rounds=2)
    calls = []

    def fake_counts(owner, repo, paths, **kwargs):
        calls.append(kwargs)
        return {"core/store.py": 20, "core/cache.py": 5}

    monkeypatch.setattr("repowiki.core.hotspots.file_commit_counts", fake_counts)

    report = build_hotspot_report(
        str(tmp_path), _scan(tmp_path), github_repo=("acme", "repo"), since="2026-12-01"
    )

    assert calls == [{"since": "2026-12-01T00:00:00Z", "token": None}]
    assert report.since == "2026-12-01T00:00:00Z"
    assert report.available and report.source == "github"
