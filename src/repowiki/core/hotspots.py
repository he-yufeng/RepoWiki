"""churn x blast radius: files that keep changing and are widely imported.

Churn alone favors noisy docs and config; import count alone favors stable
foundations. Multiplying them surfaces the files where a change is both
likely and expensive. Purely local git history plus the scanned import
graph, so no LLM calls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from repowiki.core.churn import MIN_CHURN_COMMITS, file_churn
from repowiki.core.github_history import MAX_GITHUB_FILES, file_commit_counts
from repowiki.core.graph import DependencyGraph, _get_module

_SINCE_DAYS_RE = re.compile(r"^([1-9]\d*)d$")
_SINCE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SINCE_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def normalize_since(value: str, *, now: datetime | None = None) -> str:
    """Normalize YYYY-MM-DD, a day window such as 30d, or a UTC timestamp."""
    text = value.strip()
    match = _SINCE_DAYS_RE.fullmatch(text)
    if match:
        reference = now or datetime.now(timezone.utc)
        if reference.tzinfo is None:
            reference = reference.replace(tzinfo=timezone.utc)
        else:
            reference = reference.astimezone(timezone.utc)
        cutoff = reference - timedelta(days=int(match.group(1)))
    else:
        try:
            if _SINCE_DATE_RE.fullmatch(text):
                cutoff = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            elif _SINCE_TIMESTAMP_RE.fullmatch(text):
                cutoff = datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc
                )
            else:
                raise ValueError
        except ValueError as error:
            raise ValueError(
                "expected YYYY-MM-DD, an ISO UTC timestamp, or a day window such as 30d"
            ) from error
    return cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class HotspotEntry:
    """one ranked file: how often it changed and how many files import it."""

    path: str
    touches: int
    importers: int
    score: int


@dataclass
class HotspotReport:
    """repo-wide hotspot ranking, or an explicit thin-history result.

    `source` is "local" when the ranking came from local git history,
    "github" when --github-history supplied per-file counts for a shallow
    clone, and None when there is no usable ranking.
    """

    root: str
    commits: int
    entries: list[HotspotEntry] = field(default_factory=list)
    source: str | None = None
    queried_files: int = 0
    since: str | None = None

    @property
    def available(self) -> bool:
        return self.source is not None


def build_hotspot_report(
    root: str,
    graph: DependencyGraph,
    limit: int = 20,
    github_repo: tuple[str, str] | None = None,
    token: str | None = None,
    since: str | None = None,
) -> HotspotReport:
    """rank scanned files by touches * (1 + direct importers).

    Only files in the scanned import graph are ranked, so unsupported or
    ignored files never pad the list. Ties break on touches, then path. With
    thin local history and `github_repo`, the top files by direct importers
    get one bounded GitHub commits request each instead. `since` restricts
    both local and GitHub counts to one normalized UTC window.
    """
    since_value = normalize_since(since) if since is not None else None
    churn, commits = file_churn(root, since=since_value)
    report = HotspotReport(root=root, commits=commits, since=since_value)
    if commits >= MIN_CHURN_COMMITS:
        indexed = set(graph.graph.nodes)
        entries: list[HotspotEntry] = []
        for path, touches in churn.items():
            if path not in indexed:
                continue
            importers = graph.graph.in_degree(path)
            entries.append(
                HotspotEntry(
                    path=path,
                    touches=touches,
                    importers=importers,
                    score=touches * (1 + importers),
                )
            )
        entries.sort(key=lambda entry: (-entry.score, -entry.touches, entry.path))
        report.entries = entries[:limit]
        report.source = "local"
        return report

    if github_repo is None:
        return report
    indexed = set(graph.graph.nodes)
    candidates = sorted(
        indexed, key=lambda path: (-graph.graph.in_degree(path), path)
    )[:MAX_GITHUB_FILES]
    if not candidates:
        return report
    counts = file_commit_counts(
        github_repo[0], github_repo[1], candidates, since=since_value, token=token
    )
    if counts is None:
        return report
    entries = []
    for path in candidates:
        touches = counts.get(path, 0)
        if touches == 0:
            continue
        importers = graph.graph.in_degree(path)
        entries.append(
            HotspotEntry(
                path=path,
                touches=touches,
                importers=importers,
                score=touches * (1 + importers),
            )
        )
    entries.sort(key=lambda entry: (-entry.score, -entry.touches, entry.path))
    report.entries = entries[:limit]
    report.source = "github"
    report.queried_files = len(candidates)
    return report


@dataclass
class CardHotspotFill:
    """per-module hotspots derived from bounded GitHub commit counts."""

    hotspots: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    queried_files: int = 0


def card_hotspot_candidates(
    graph: DependencyGraph,
    modules: list[str],
    limit: int = MAX_GITHUB_FILES,
) -> list[str]:
    """Pick at most `limit` indexed files for per-module GitHub commit counts.

    Requests are spread round-robin across the cards so a small budget still
    reaches every module; within a module, files with more direct importers
    come first and the path breaks ties. Only files in the scanned import
    graph qualify, matching the local hotspot ranking.
    """
    if limit <= 0:
        return []
    ordered_modules = list(dict.fromkeys(modules))
    grouped: dict[str, list[str]] = {module: [] for module in ordered_modules}
    for path in graph.graph.nodes:
        module = _get_module(path)
        if module in grouped:
            grouped[module].append(path)
    for paths in grouped.values():
        paths.sort(key=lambda path: (-graph.graph.in_degree(path), path))
    picked: list[str] = []
    while len(picked) < limit:
        progressed = False
        for module in ordered_modules:
            bucket = grouped[module]
            if not bucket:
                continue
            picked.append(bucket.pop(0))
            progressed = True
            if len(picked) == limit:
                break
        if not progressed:
            break
    return picked


def github_card_hotspots(
    graph: DependencyGraph,
    modules: list[str],
    github_repo: tuple[str, str],
    *,
    token: str | None = None,
    limit: int = MAX_GITHUB_FILES,
    per_module: int = 3,
) -> CardHotspotFill | None:
    """Per-module hotspots from at most `limit` GitHub commit-count requests.

    Returns None when any request fails so a partial count never turns into a
    ranking. Only candidate files count, files with zero commits are left out,
    and each module is capped at `per_module` paths sorted by touches then path.
    """
    candidates = card_hotspot_candidates(graph, modules, limit=limit)
    if not candidates:
        return CardHotspotFill()
    counts = file_commit_counts(github_repo[0], github_repo[1], candidates, token=token)
    if counts is None:
        return None
    candidate_set = set(candidates)
    hotspots: dict[str, list[tuple[str, int]]] = {}
    for module in dict.fromkeys(modules):
        ranked = sorted(
            (
                (path, touches)
                for path, touches in counts.items()
                if path in candidate_set and touches > 0 and _get_module(path) == module
            ),
            key=lambda item: (-item[1], item[0]),
        )
        if ranked and per_module > 0:
            hotspots[module] = ranked[:per_module]
    return CardHotspotFill(hotspots=hotspots, queried_files=len(candidates))
