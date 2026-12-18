"""Select test files affected by a set of changed repository paths.

The selection is deliberately static: it follows the resolved import graph
built for the current worktree and reports test-file importers, directly or
through helpers and source modules. Dynamic imports, pytest fixture
auto-discovery and untested paths outside the graph are not inferred.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .graph import DependencyGraph, shortest_paths_to_target
from .testmap import is_test_file


@dataclass(frozen=True)
class AffectedTestHit:
    """One test file that reaches a changed path, its shortest distance and optional witness."""

    path: str
    hops: int
    witness: tuple[str, ...] = ()


@dataclass
class AffectedEntry:
    """The affected tests attributed to one changed path."""

    path: str
    change: str
    tests: list[AffectedTestHit] = field(default_factory=list)
    old_path: str = ""


@dataclass
class AffectedReport:
    """Stable, JSON-serialisable result of an affected-tests selection."""

    changed: list[AffectedEntry] = field(default_factory=list)
    unindexed: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)


def build_affected_report(
    graph: DependencyGraph,
    changes: list[tuple[str, str, str]],
    *,
    max_depth: int | None = None,
    explain: bool = False,
) -> AffectedReport:
    """Map ``(change, path, old_path)`` triples to affected test files.

    ``change`` uses the same one-letter statuses as ``diff_files`` (A, M, D,
    R). Paths not present in the graph are reported as unindexed rather than
    raising. Results are sorted by path and hop count for stable output. With
    ``explain=True`` each test hit also carries one shortest import path from
    the test to the changed file.
    """
    report = AffectedReport()
    seen_tests: set[str] = set()
    for change, path, old_path in sorted(changes, key=lambda item: item[1]):
        if path not in graph.graph:
            report.unindexed.append(path)
            continue
        hits: list[AffectedTestHit] = []
        if is_test_file(path):
            hits.append(AffectedTestHit(path=path, hops=0, witness=(path,) if explain else ()))
        test_dependents = [
            (dependent, distance)
            for dependent, distance in graph.impact_of(path, max_depth=max_depth)
            if is_test_file(dependent)
        ]
        witnesses = (
            shortest_paths_to_target(
                graph.graph, {path}, origins={d for d, _ in test_dependents}, max_depth=max_depth
            )
            if explain and test_dependents
            else {}
        )
        for dependent, distance in test_dependents:
            hits.append(AffectedTestHit(
                path=dependent,
                hops=distance,
                witness=tuple(witnesses.get(dependent, ())),
            ))
        hits.sort(key=lambda hit: (hit.hops, hit.path))
        report.changed.append(AffectedEntry(path=path, change=change, tests=hits, old_path=old_path))
        seen_tests.update(hit.path for hit in hits)
    report.unindexed.sort()
    report.tests = sorted(seen_tests)
    return report
