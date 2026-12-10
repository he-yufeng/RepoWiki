"""churn x blast radius: files that keep changing and are widely imported.

Churn alone favors noisy docs and config; import count alone favors stable
foundations. Multiplying them surfaces the files where a change is both
likely and expensive. Purely local git history plus the scanned import
graph, so no LLM calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from repowiki.core.churn import MIN_CHURN_COMMITS, file_churn
from repowiki.core.graph import DependencyGraph


@dataclass
class HotspotEntry:
    """one ranked file: how often it changed and how many files import it."""

    path: str
    touches: int
    importers: int
    score: int


@dataclass
class HotspotReport:
    """repo-wide hotspot ranking, or an explicit thin-history result."""

    root: str
    commits: int
    entries: list[HotspotEntry] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return self.commits >= MIN_CHURN_COMMITS


def build_hotspot_report(
    root: str, graph: DependencyGraph, limit: int = 20
) -> HotspotReport:
    """rank scanned files by touches * (1 + direct importers).

    Only files in the scanned import graph are ranked, so unsupported or
    ignored files never pad the list. Ties break on touches, then path.
    """
    churn, commits = file_churn(root)
    report = HotspotReport(root=root, commits=commits)
    if not report.available:
        return report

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
    return report
