"""Module coupling: afferent/efferent counts and instability per module.

Modules are the same groups the Mermaid module diagram uses: paths under
src/lib/pkg/internal/app expose their child directory, other paths expose
their first directory, and top-level files land in "root". Only resolved
import edges that cross a module boundary count; internal edges and
unresolved imports are ignored. Zero LLM calls.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from repowiki.core.graph import DependencyGraph, _get_module


@dataclass
class ModuleCoupling:
    """one module's fan-in (afferent), fan-out (efferent) and instability.

    `afferent` is the number of distinct other modules that import it;
    `efferent` is the number of distinct other modules it imports.
    `instability` is Ce / (Ca + Ce), or 0.0 for a module with no external
    edges, so a stable core sits near 0 and a volatile edge sits near 1.
    `imports` and `imported_by` name those distinct modules, sorted.
    """

    module: str
    files: int
    afferent: int
    efferent: int
    instability: float
    imports: list[str] = field(default_factory=list)
    imported_by: list[str] = field(default_factory=list)


@dataclass
class CouplingReport:
    root: str
    modules: list[ModuleCoupling] = field(default_factory=list)
    files: int = 0
    inter_module_edges: int = 0


def build_coupling_report(root: str, graph: DependencyGraph) -> CouplingReport:
    """Compute per-module coupling from the resolved import graph.

    Distinct module pairs count once, so many file-level imports between
    two modules still show as one dependency. Modules sort by instability
    (most unstable first), then by afferent coupling and name.
    """
    module_files: dict[str, int] = {}
    for node in graph.graph.nodes:
        module = _get_module(node)
        module_files[module] = module_files.get(module, 0) + 1

    module_edges: set[tuple[str, str]] = set()
    for importer, dependency in graph.graph.edges:
        source = _get_module(importer)
        target = _get_module(dependency)
        if source != target:
            module_edges.add((source, target))

    afferent = dict.fromkeys(module_files, 0)
    efferent = dict.fromkeys(module_files, 0)
    imports: dict[str, set[str]] = {module: set() for module in module_files}
    imported_by: dict[str, set[str]] = {module: set() for module in module_files}
    for source, target in module_edges:
        efferent[source] += 1
        afferent[target] += 1
        imports[source].add(target)
        imported_by[target].add(source)

    modules: list[ModuleCoupling] = []
    for module, count in module_files.items():
        ca = afferent[module]
        ce = efferent[module]
        total = ca + ce
        modules.append(
            ModuleCoupling(
                module=module,
                files=count,
                afferent=ca,
                efferent=ce,
                instability=ce / total if total else 0.0,
                imports=sorted(imports[module]),
                imported_by=sorted(imported_by[module]),
            )
        )
    modules.sort(key=lambda entry: (-entry.instability, -entry.afferent, entry.module))
    return CouplingReport(
        root=root,
        modules=modules,
        files=len(graph.graph.nodes),
        inter_module_edges=len(module_edges),
    )


def serialize_coupling(report: CouplingReport) -> dict:
    """JSON-ready shape shared by the CLI and the HTTP endpoint."""
    return {
        "root": report.root,
        "counts": {
            "modules": len(report.modules),
            "files": report.files,
            "inter_module_edges": report.inter_module_edges,
        },
        "modules": [
            {
                "module": entry.module,
                "files": entry.files,
                "afferent": entry.afferent,
                "efferent": entry.efferent,
                "instability": round(entry.instability, 4),
                "imports": entry.imports,
                "imported_by": entry.imported_by,
            }
            for entry in report.modules
        ],
    }
