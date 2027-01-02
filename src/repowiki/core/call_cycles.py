"""Static groups of Python functions that call each other in a cycle.

Zero LLM calls: reuse the deterministic call graph, including direct
self-recursion, and report each strongly connected group with one closed
witness path. Unresolved calls and dynamic dispatch stay outside the graph.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx

from .callgraph import build_call_graph
from .graph import shortest_path
from .models import ProjectContext


@dataclass
class CallCycleReport:
    python_files: int = 0
    files_analyzed: int = 0
    functions: int = 0
    cycles: list[tuple[list[str], list[str]]] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def find_call_cycles(
    edges: dict[str, set[str]], nodes: set[str]
) -> list[tuple[list[str], list[str]]]:
    """Return each strongly connected call group and one closed witness path."""
    graph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    for source, targets in edges.items():
        for target in targets:
            graph.add_edge(source, target)
    groups = []
    for component in nx.strongly_connected_components(graph):
        members = sorted(component)
        if len(members) > 1 or members[0] in edges.get(members[0], set()):
            groups.append(members)
    groups.sort(key=lambda members: (-len(members), members[0]))

    cycles: list[tuple[list[str], list[str]]] = []
    for members in groups:
        start = members[0]
        if len(members) == 1:
            cycles.append((members, [start, start]))
            continue
        subgraph = graph.subgraph(members)
        for neighbor in sorted(subgraph.successors(start)):
            if neighbor == start:
                continue
            back = shortest_path(subgraph, neighbor, start)
            if back is not None:
                cycles.append((members, [start, *back]))
                break
    return cycles


def build_call_cycle_report(project: ProjectContext) -> CallCycleReport:
    """Find mutual and direct static recursion across scanned Python files."""
    python_files = [file for file in project.files if file.language == "python"]
    parse_errors: list[dict] = []
    edges, nodes = build_call_graph(
        project, cap=False, include_self=True, parse_errors=parse_errors
    )
    parsed_inputs = sum(1 for file in python_files if file.content or file.preview)
    report = CallCycleReport(
        python_files=len(python_files),
        files_analyzed=parsed_inputs - len(parse_errors),
        functions=len(nodes),
        cycles=find_call_cycles(edges, nodes),
        parse_errors=parse_errors,
    )
    return report


def serialize_call_cycles(report: CallCycleReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    return {
        "root": root,
        "counts": {
            "python_files": report.python_files,
            "files_analyzed": report.files_analyzed,
            "functions": report.functions,
            "cycles": len(report.cycles),
            "parse_errors": len(report.parse_errors),
        },
        "cycles": [{"functions": members, "witness": path} for members, path in report.cycles],
        "parse_errors": report.parse_errors,
        "notes": (
            "Flags groups of Python functions that call each other in a cycle, including "
            "direct self-recursion. Calls follow the same static resolution as callers and "
            "callees; dynamic dispatch, unresolved names and indirect references are not "
            "modelled. Each group lists one closed witness path, not every possible cycle."
        ),
    }
