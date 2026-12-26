"""Git commit authors per scanned file.

This is the history-based companion to hotspots: instead of ranking files by
churn, it answers who has been changing them. One bounded `git log` pass reads
author names and changed paths; no LLM calls, no network. Repositories without
usable local history return an explicit unavailable report.
"""

from __future__ import annotations

import logging
import os
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

log = logging.getLogger(__name__)

LOG_COMMITS = 500  # history window; matches the churn scan bound
_TIMEOUT = 10


@dataclass(frozen=True)
class OwnerCount:
    name: str
    commits: int


@dataclass
class FileOwners:
    path: str
    commits: int
    owners: list[OwnerCount] = field(default_factory=list)


@dataclass
class OwnerReport:
    root: str
    commits: int = 0
    files: list[FileOwners] = field(default_factory=list)
    authors: list[OwnerCount] = field(default_factory=list)
    since: str | None = None
    available: bool = False


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _is_repo_root(root: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", root, "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode != 0:
        return False
    top = result.stdout.strip()
    return bool(top) and os.path.realpath(top) == os.path.realpath(root)


def _since_epoch(since: str | None) -> float | None:
    if since is None:
        return None
    try:
        moment = datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError as error:
        raise ValueError(f"invalid since timestamp: {since}") from error
    return moment.timestamp()


def build_owners_report(
    root: str,
    *,
    paths: list[str] | None = None,
    since: str | None = None,
    limit: int = 20,
    per_file: int = 3,
) -> OwnerReport:
    """Rank files and authors by commit count from bounded local git history.

    Only paths in ``paths`` (when given) are counted, so unsupported or ignored
    files do not enter the report. Author names come from ``%aN`` (mailmap
    aware) and are grouped by exact name; merge commits are skipped. ``since``
    is a normalized UTC timestamp filtered against each commit's committer
    time, and the root must be the repository top level so paths line up.
    """
    cutoff = _since_epoch(since)
    if not _is_repo_root(root):
        return OwnerReport(root=root, since=since)
    command = [
        "git", "-c", "core.quotepath=false", "-C", root,
        "log", "-n", str(LOG_COMMITS), "--no-merges",
        "--name-only", "--pretty=format:%x00%aN%x1f%ct",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        log.debug("git log unavailable for %s: %s", root, error)
        return OwnerReport(root=root, since=since)
    if result.returncode != 0:
        log.debug("git log failed for %s: %s", root, result.stderr.strip()[:200])
        return OwnerReport(root=root, since=since)

    wanted = {_posix(path) for path in paths} if paths is not None else None
    file_counts: Counter[str] = Counter()
    file_authors: dict[str, Counter[str]] = defaultdict(Counter)
    author_counts: Counter[str] = Counter()
    commits = 0
    author = ""
    in_window = False
    author_counted = False
    seen_paths: set[str] = set()
    for line in result.stdout.splitlines():
        if line.startswith("\x00"):
            fields = line[1:].split("\x1f", 1)
            author = fields[0].strip() or "(unknown)"
            try:
                timestamp = float(fields[1]) if len(fields) > 1 else 0.0
            except ValueError:
                timestamp = 0.0
            in_window = cutoff is None or timestamp >= cutoff
            if in_window:
                commits += 1
            author_counted = False
            seen_paths = set()
            continue
        if not in_window:
            continue
        path = _posix(line.strip())
        if not path or path in seen_paths or (wanted is not None and path not in wanted):
            continue
        seen_paths.add(path)
        file_counts[path] += 1
        file_authors[path][author] += 1
        if not author_counted:
            author_counts[author] += 1
            author_counted = True

    report = OwnerReport(
        root=root,
        commits=commits,
        since=since,
        available=commits > 0,
    )
    if not report.available:
        return report
    ranked = sorted(file_counts, key=lambda path: (-file_counts[path], path))[:limit]
    for path in ranked:
        owners = sorted(
            file_authors[path].items(), key=lambda item: (-item[1], item[0])
        )[:per_file]
        report.files.append(
            FileOwners(
                path=path,
                commits=file_counts[path],
                owners=[OwnerCount(name=name, commits=count) for name, count in owners],
            )
        )
    report.authors = [
        OwnerCount(name=name, commits=count)
        for name, count in sorted(
            author_counts.items(), key=lambda item: (-item[1], item[0])
        )[:limit]
    ]
    return report


def serialize_owners(report: OwnerReport, root: str | None = None) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    payload: dict = {
        "root": root if root is not None else report.root,
        "commits": report.commits,
        "available": report.available,
    }
    if report.since is not None:
        payload["since"] = report.since
    payload["authors"] = [
        {"name": owner.name, "commits": owner.commits}
        for owner in report.authors
    ]
    payload["files"] = [
        {
            "path": entry.path,
            "commits": entry.commits,
            "owners": [
                {
                    "name": owner.name,
                    "commits": owner.commits,
                    "share": round(owner.commits / entry.commits, 4),
                }
                for owner in entry.owners
            ],
        }
        for entry in report.files
    ]
    return payload
