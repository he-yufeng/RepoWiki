"""hotspots command: churn weighted by direct import blast radius."""

import json
import subprocess

from click.testing import CliRunner

from repowiki.cli import cli
from repowiki.core.churn import MIN_CHURN_COMMITS
from repowiki.core.graph import DependencyGraph
from repowiki.core.hotspots import build_hotspot_report
from repowiki.core.models import ProjectContext
from repowiki.core.scanner import scan_directory


def _git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def _commit(root, message):
    _git(root, "add", "-A")
    _git(root, "commit", "-m", message)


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
