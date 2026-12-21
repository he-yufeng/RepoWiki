"""Conservative dead-module candidates from resolved static import edges.

A candidate is a scanned regular Python module that no other scanned file
imports. Package initializers, test code and scanner-known entry points are
skipped because they are loaded by convention rather than by an import edge.
Dynamic loading, packaging entry points and plugin registration are not
followed, so this is a review shortlist rather than proof that a module can
be deleted.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .graph import DependencyGraph
from .models import ProjectContext
from .testmap import is_test_path


@dataclass
class DeadModuleReport:
    """Scanned Python modules and the subset with no inbound import edge."""

    python_files: int = 0
    candidates: list[str] = field(default_factory=list)
    entrypoints_skipped: int = 0
    tests_skipped: int = 0
    initializers_skipped: int = 0


def build_dead_module_report(project: ProjectContext) -> DeadModuleReport:
    graph = DependencyGraph.build_from_project(project)
    imported = {target for _, target in graph.graph.edges()}
    report = DeadModuleReport()
    for file in project.files:
        if file.language != "python":
            continue
        path = file.path.replace(os.sep, "/")
        report.python_files += 1
        if is_test_path(path):
            report.tests_skipped += 1
            continue
        if path.rsplit("/", 1)[-1] == "__init__.py":
            report.initializers_skipped += 1
            continue
        if file.is_entrypoint:
            report.entrypoints_skipped += 1
            continue
        if path not in imported:
            report.candidates.append(path)
    report.candidates.sort()
    return report


def serialize_dead_modules(report: DeadModuleReport, root: str) -> dict:
    return {
        "root": root,
        "candidates": report.candidates,
        "counts": {
            "python_files": report.python_files,
            "candidates": len(report.candidates),
            "entrypoints_skipped": report.entrypoints_skipped,
            "tests_skipped": report.tests_skipped,
            "initializers_skipped": report.initializers_skipped,
        },
        "notes": (
            "Static import edges only; initializers, tests and entry points are skipped, "
            "and dynamic loading or plugin registration is not followed."
        ),
    }
