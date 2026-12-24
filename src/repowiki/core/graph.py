"""dependency graph construction and PageRank ranking."""

from __future__ import annotations

import posixpath
import re
from collections import deque
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

import networkx as nx

from repowiki.core.models import ProjectContext

_JS_IMPORT_PATTERNS = [
    # import/export ... from "x"; the clause may span lines, but never crosses
    # a string, a semicolon, a call or an assignment into another statement
    re.compile(r"""\b(?:import|export)\b[^'"`;()=]*?\bfrom\s*['"]([^'"]+)['"]"""),
    # side-effect import "x"
    re.compile(r"""^\s*import\s*['"]([^'"]+)['"]""", re.MULTILINE),
    # require("x") and dynamic import("x")
    re.compile(r"""\b(?:require|import)\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
]

# import pattern regexes by language
_IMPORT_PATTERNS = {
    "python": [
        re.compile(r"^\s*import\s+([\w.]+)", re.MULTILINE),
        re.compile(r"^\s*from\s+([\w.]+)\s+import", re.MULTILINE),
    ],
    "javascript": _JS_IMPORT_PATTERNS,
    "typescript": _JS_IMPORT_PATTERNS,
    "go": [
        re.compile(r'"([^"]+)"', re.MULTILINE),
    ],
    "rust": [
        re.compile(r"^\s*use\s+([\w:]+)", re.MULTILINE),
        re.compile(r"^\s*mod\s+(\w+)", re.MULTILINE),
    ],
    "java": [
        re.compile(r"^\s*import\s+([\w.]+);", re.MULTILINE),
    ],
}

# also cover jsx/tsx/mjs etc
for alias in ("jsx", "tsx", "mjs", "cjs"):
    _IMPORT_PATTERNS[alias] = _IMPORT_PATTERNS["javascript"]


class DependencyGraph:
    """file dependency graph with PageRank scoring."""

    def __init__(self):
        self.graph = nx.DiGraph()
        self._file_paths: set[str] = set()

    @classmethod
    def build_from_project(cls, project: ProjectContext) -> DependencyGraph:
        dg = cls()
        path_set = {f.path for f in project.files}
        dg._file_paths = path_set
        py_src_index = _build_python_src_index(path_set)

        # add all files as nodes
        for f in project.files:
            dg.graph.add_node(f.path, language=f.language, lines=f.lines)

        # parse imports and create edges
        for f in project.files:
            content = f.content or f.preview
            if not content:
                continue

            patterns = _IMPORT_PATTERNS.get(f.language, [])
            for pat in patterns:
                for match in pat.finditer(content):
                    import_path = match.group(1)
                    resolved = _resolve_import(import_path, f.path, f.language, path_set, py_src_index=py_src_index)
                    if resolved and resolved != f.path:
                        dg.graph.add_edge(f.path, resolved)

        return dg

    def shortest_import_path(self, source: str, target: str) -> list[str] | None:
        """Return one shortest importer-to-importee chain, breaking ties by path."""
        for endpoint in (source, target):
            if endpoint not in self.graph:
                raise ValueError(f"{endpoint!r} is not indexed")
        return shortest_path(self.graph, source, target)

    def impact_of(self, path: str, max_depth: int | None = None) -> list[tuple[str, int]]:
        """Return files that import path, transitively, nearest first."""
        if path not in self.graph:
            raise ValueError(f"{path!r} is not indexed")

        distances = nx.single_source_shortest_path_length(self.graph.reverse(copy=False), path, cutoff=max_depth)
        return sorted(
            ((node, distance) for node, distance in distances.items() if distance),
            key=lambda item: (item[1], item[0]),
        )

    def _scope_files(self, source: str, target: str) -> tuple[set[str], set[str]]:
        def select(scope: str) -> set[str]:
            files = {path for path in self.graph if path == scope or path.startswith(scope + "/")}
            if not files:
                raise ValueError(f"{scope!r} matches no indexed files")
            return files

        importers, dependencies = select(source), select(target)
        if not importers.isdisjoint(dependencies):
            raise ValueError(f"Scopes {source!r} and {target!r} overlap")
        return importers, dependencies

    def direct_imports_between(self, source: str, target: str) -> list[tuple[str, str]]:
        """Return direct edges between two disjoint repo-relative path scopes."""
        importers, dependencies = self._scope_files(source, target)
        return sorted(
            (path, dependency)
            for path in importers
            for dependency in self.graph.successors(path)
            if dependency in dependencies
        )

    def transitive_imports_between(self, source: str, target: str) -> list[list[str]]:
        """Return one shortest witness chain per source file that reaches the target scope.

        Chains follow resolved import edges only; ties pick the lexicographically
        smallest next hop, so the witness for a given graph is deterministic.
        """
        importers, dependencies = self._scope_files(source, target)
        paths = shortest_paths_to_target(self.graph, dependencies, origins=importers)
        return [paths[origin] for origin in sorted(paths)]

    def import_snapshot(self) -> dict[str, list[dict]]:
        """Return every indexed file and resolved import edge in stable order."""
        files = [
            {"path": node, **self.graph.nodes[node]}
            for node in sorted(self.graph.nodes)
        ]
        edges = [
            {"importer": importer, "dependency": dependency}
            for importer, dependency in sorted(self.graph.edges)
        ]
        return {"files": files, "edges": edges}

    def rank_files(self) -> list[tuple[str, float]]:
        """return files ranked by PageRank (most important first)."""
        if not self.graph.nodes:
            return []
        try:
            scores = _pagerank_power_iteration(self.graph, alpha=0.85)
        except Exception:
            # fallback: uniform scores if PageRank fails (convergence, etc.)
            scores = {n: 1.0 / len(self.graph) for n in self.graph}
        return sorted(scores.items(), key=lambda x: -x[1])

    def get_core_files(self, top_n: int = 10) -> list[str]:
        """top N most important files by PageRank."""
        return [path for path, _ in self.rank_files()[:top_n]]

    def get_module_dependencies(self) -> dict[str, set[str]]:
        """edges between top-level directory modules."""
        deps: dict[str, set[str]] = {}
        for src, dst in self.graph.edges:
            src_mod = _get_module(src)
            dst_mod = _get_module(dst)
            if src_mod != dst_mod:
                deps.setdefault(src_mod, set()).add(dst_mod)
        return deps

    def to_mermaid(self) -> str:
        """generate a Mermaid flowchart of inter-module dependencies."""
        mod_deps = self.get_module_dependencies()
        if not mod_deps:
            return ""

        lines = ["graph TD"]
        seen_edges = set()
        for src, targets in sorted(mod_deps.items()):
            for dst in sorted(targets):
                edge = (src, dst)
                if edge not in seen_edges:
                    seen_edges.add(edge)
                    # sanitize node names for Mermaid
                    s = _mermaid_id(src)
                    d = _mermaid_id(dst)
                    lines.append(f"  {s}[{src}] --> {d}[{dst}]")

        return "\n".join(lines)

    def get_entry_points(self) -> list[str]:
        """files with few incoming edges that still import other modules.

        These are likely top-level entry points: little or nothing in the
        project depends on them, yet they pull in other code. Files with no
        edges at all are not entry points -- see find_isolated_files().
        """
        entries = []
        for node in self.graph.nodes:
            if self.graph.in_degree(node) <= 1 and self.graph.out_degree(node) > 0:
                entries.append(node)
        return entries

    def find_isolated_files(self) -> list[str]:
        """files with no import edges in either direction -- likely dead code.

        An isolated file imports nothing in the project and is imported by
        nothing: a stray script, dead code, or a module that should be wired in
        but never was. Distinct from an entry point, which does pull in other
        modules. Deterministic.
        """
        isolated = [
            node
            for node in self.graph.nodes
            if self.graph.in_degree(node) == 0 and self.graph.out_degree(node) == 0
        ]
        return sorted(isolated)

    def find_circular_dependencies(self, limit: int | None = 10) -> list[list[str]]:
        """groups of files that import each other in a cycle.

        Circular dependencies make a codebase harder to read and refactor -- you
        can't fully understand one file without the others, and they invite
        import-time ordering bugs. Returns each strongly connected component of
        more than one file (a genuine cycle), largest first. Deterministic.
        Pass None to return every group.
        """
        cycles = [
            sorted(scc) for scc in nx.strongly_connected_components(self.graph) if len(scc) > 1
        ]
        cycles.sort(key=lambda c: (-len(c), c[0]))
        return cycles[:limit]

    def import_cycles(self) -> list[tuple[list[str], list[str]]]:
        """Return each circular group and one closed import path inside it."""
        cycles = []
        for members in self.find_circular_dependencies(limit=None):
            graph = self.graph.subgraph(members)
            start = members[0]
            neighbor = min(node for node in graph.successors(start) if node != start)
            back = shortest_path(graph, neighbor, start)
            assert back is not None  # The members are strongly connected.
            cycles.append((members, [start, *back]))
        return cycles


def shortest_path(graph: nx.DiGraph, source: str, target: str) -> list[str] | None:
    if source == target:
        return [source]
    parents: dict[str, str] = {}
    for parent, child in nx.bfs_edges(graph, source, sort_neighbors=sorted):
        parents[child] = parent
        if child == target:
            chain = [target]
            while chain[-1] != source:
                chain.append(parents[chain[-1]])
            return list(reversed(chain))
    return None


def shortest_paths_to_target(
    graph: nx.DiGraph,
    targets: Iterable[str],
    *,
    origins: Iterable[str] | None = None,
    max_depth: int | None = None,
) -> dict[str, list[str]]:
    """Return one shortest witness path for each requested origin that reaches a target.

    Reverse BFS seeded by the targets assigns shortest hop counts. Each witness
    then walks forward through the alphabetically first next hop among shortest
    successors, so equal-length ties stay deterministic. A target maps to a
    single-node path with zero hops. Without origins, every reachable node is
    returned.
    """
    distance = {target: 0 for target in sorted(targets)}
    queue = deque(distance)
    while queue:
        node = queue.popleft()
        if max_depth is not None and distance[node] >= max_depth:
            continue
        for predecessor in sorted(graph.predecessors(node)):
            if predecessor not in distance:
                distance[predecessor] = distance[node] + 1
                queue.append(predecessor)
    selected = sorted(distance) if origins is None else sorted(set(origins) & distance.keys())
    paths: dict[str, list[str]] = {}
    for origin in selected:
        chain = [origin]
        while distance[chain[-1]] > 0:
            chain.append(min(
                successor
                for successor in graph.successors(chain[-1])
                if distance.get(successor) == distance[chain[-1]] - 1
            ))
        paths[origin] = chain
    return paths


def _pagerank_power_iteration(
    graph: nx.DiGraph,
    alpha: float = 0.85,
    max_iter: int = 100,
    tol: float = 1.0e-6,
) -> dict[str, float]:
    """PageRank via plain power iteration.

    networkx 3.6 moved its own implementation onto scipy, which RepoWiki does
    not depend on -- and pulling in scipy for one algorithm is a bad trade for
    a CLI install. This is the textbook iterative version, deterministic.
    """
    nodes = list(graph.nodes)
    n = len(nodes)
    if n == 0:
        return {}
    out_degree = {node: graph.out_degree(node) for node in nodes}
    scores = {node: 1.0 / n for node in nodes}
    for _ in range(max_iter):
        # dangling nodes (no out-edges) redistribute their share uniformly
        dangling = sum(scores[node] for node in nodes if out_degree[node] == 0)
        new_scores = {}
        for node in nodes:
            incoming = sum(
                scores[pred] / out_degree[pred]
                for pred in graph.predecessors(node)
                if out_degree[pred] > 0
            )
            new_scores[node] = (1 - alpha) / n + alpha * (incoming + dangling / n)
        if sum(abs(new_scores[node] - scores[node]) for node in nodes) < tol:
            scores = new_scores
            break
        scores = new_scores
    return scores


def _get_module(path: str) -> str:
    parts = Path(path).parts
    if len(parts) <= 1:
        return "root"
    mod = parts[0]
    if mod in ("src", "lib", "pkg", "internal", "app") and len(parts) > 2:
        return parts[1]
    return mod


def _mermaid_id(name: str) -> str:
    """make a valid Mermaid node ID from a module name."""
    return re.sub(r"[^a-zA-Z0-9_]", "_", name)


def _build_python_src_index(known_paths: set[str]) -> dict[str, str | None]:
    """Map nested src-layout modules to files, or None when ambiguous."""
    roots = {path.removesuffix("pyproject.toml") + "src" for path in known_paths if path.endswith("/pyproject.toml")}
    if not roots:
        return {}

    index: dict[str, str | None] = {}
    for path in known_paths:
        if not path.endswith(".py"):
            continue
        parts = path.split("/")
        for i in range(len(parts) - 2, 0, -1):
            if parts[i] != "src" or "/".join(parts[:i + 1]) not in roots:
                continue
            module = "/".join(parts[i + 1:]).removesuffix(".py")
            if module != "__init__":
                module = module.removesuffix("/__init__")
                index[module] = None if module in index else path
            break
    return index


def _resolve_import(
    import_path: str,
    source_file: str,
    language: str,
    known_paths: set[str],
    *,
    py_src_index: dict[str, str | None] | None = None,
) -> str | None:
    """try to resolve an import string to an actual file path in the project."""
    if language in ("python", "pyi"):
        rel = _resolve_python_module(import_path, source_file)
        candidates = [
            f"{rel}.py",
            f"{rel}/__init__.py",
        ]
        if not rel.startswith("src/"):
            candidates.extend([f"src/{rel}.py", f"src/{rel}/__init__.py"])
    elif language in ("javascript", "typescript", "jsx", "tsx", "mjs", "cjs"):
        if import_path.startswith("."):
            base_dir = str(PurePosixPath(source_file).parent)
            rel = posixpath.normpath(posixpath.join(base_dir, import_path))
        else:
            rel = import_path
        candidates = [
            rel,
            f"{rel}.ts", f"{rel}.tsx", f"{rel}.js", f"{rel}.jsx",
            f"{rel}.mjs", f"{rel}.cjs",
            f"{rel}/index.ts", f"{rel}/index.tsx", f"{rel}/index.js",
            f"{rel}/index.jsx", f"{rel}/index.mjs", f"{rel}/index.cjs",
        ]
    elif language == "go":
        # go imports are package paths, hard to resolve without go.mod
        parts = import_path.split("/")
        if len(parts) >= 2:
            candidates = [f"{'/'.join(parts[-2:])}.go"]
        else:
            return None
    elif language == "rust":
        rel = import_path.split("::")[0].replace("::", "/")
        candidates = [f"src/{rel}.rs", f"src/{rel}/mod.rs", f"{rel}.rs"]
    elif language == "java":
        rel = import_path.replace(".", "/")
        candidates = [f"src/main/java/{rel}.java", f"{rel}.java"]
    else:
        return None

    for c in candidates:
        c = posixpath.normpath(c.replace("\\", "/"))
        if c in known_paths:
            return c

    if py_src_index and language in ("python", "pyi") and not import_path.startswith("."):
        return py_src_index.get(rel)
    return None


def _resolve_python_module(import_path: str, source_file: str) -> str:
    leading_dots = len(import_path) - len(import_path.lstrip("."))
    module = import_path[leading_dots:].replace(".", "/")
    if not leading_dots:
        return module

    source_dir = PurePosixPath(source_file.replace("\\", "/")).parent.parts
    keep = max(0, len(source_dir) - leading_dots + 1)
    parts = [*source_dir[:keep]]
    if module:
        parts.extend(module.split("/"))
    return "/".join(parts)
