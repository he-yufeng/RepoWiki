"""Deterministic Python call graph, built from the AST — no LLM involved.

Scope is deliberately narrow: same-file calls, `self.` methods within their
class, explicit `from x import f` calls, imported class methods called through
`Class.method`, and functions called through a direct `import m [as alias]`
binding. Everything else (instance attributes, chained attributes, dynamic
dispatch, dunder plumbing) is skipped rather than guessed. The graph is for
orientation, not proof.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass

import networkx as nx

from .graph import _build_python_src_index, _resolve_import, shortest_paths_to_target
from .models import ProjectContext

# Orientation aid, not a build artifact: cap the picture so a huge project
# still renders something readable instead of a hairball.
MAX_NODES = 120
MAX_EDGES = 300


@dataclass
class _Def:
    node: ast.FunctionDef | ast.AsyncFunctionDef
    file: str
    qualname: str  # "Class.method" or "func" (nested funcs get dotted too)

    @property
    def node_id(self) -> str:
        return f"{self.file}:{self.qualname}"


def _collect_defs(tree: ast.Module, path: str) -> list[_Def]:
    defs: list[_Def] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                defs.append(_Def(node=child, file=path, qualname=qual))
                walk(child, f"{qual}.")
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.")
            else:
                walk(child, prefix)

    walk(tree, "")
    return defs


def _import_bindings(
    tree: ast.Module, path: str, path_set: set[str], py_src_index: dict[str, str | None],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Resolve explicit import bindings to project files.

    Returns ``from x import name`` bindings as local name -> (file, original
    name) and direct ``import x [as alias]`` bindings as local name -> file.
    Dotted imports without an alias bind a package name rather than a module,
    so they are left out instead of guessing an attribute chain.
    """
    from_imports: dict[str, tuple[str, str]] = {}
    module_imports: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            target = _resolve_import(
                node.module, path, "python", path_set, py_src_index=None if node.level else py_src_index,
            )
            if target:
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    from_imports[alias.asname or alias.name] = (target, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                target = _resolve_import(
                    alias.name, path, "python", path_set, py_src_index=py_src_index,
                )
                if not target:
                    continue
                if alias.asname:
                    module_imports[alias.asname] = target
                elif "." not in alias.name:
                    module_imports[alias.name] = target
    return from_imports, module_imports


def _explicit_imports(
    tree: ast.Module, path: str, path_set: set[str], py_src_index: dict[str, str | None],
) -> dict[str, str]:
    """Map names brought in by `from m import f` to the defining file, when the
    module resolves inside the project."""
    from_imports, _ = _import_bindings(tree, path, path_set, py_src_index)
    return {local: target for local, (target, _name) in from_imports.items()}


def build_call_graph(
    project: ProjectContext,
    *,
    cap: bool = True,
    include_self: bool = False,
    parse_errors: list[dict] | None = None,
) -> tuple[dict[str, set[str]], set[str]]:
    """Return caller -> callee edges and every indexed definition node."""
    py_files = [f for f in project.files if f.language == "python" and (f.content or f.preview)]
    path_set = {f.path for f in project.files}
    py_src_index = _build_python_src_index(path_set)

    defs_by_file: dict[str, list[_Def]] = {}
    by_id: dict[str, _Def] = {}
    bare: dict[str, list[_Def]] = {}
    trees: dict[str, ast.Module] = {}
    for f in py_files:
        try:
            tree = ast.parse(f.content or f.preview or "")
        except (SyntaxError, ValueError, MemoryError) as exc:
            if parse_errors is not None:
                line = getattr(exc, "lineno", None)
                parse_errors.append({
                    "path": f.path.replace(os.sep, "/"),
                    "line": line if isinstance(line, int) and line > 0 else 1,
                    "error": "invalid Python syntax",
                })
            continue
        trees[f.path] = tree
        defs = _collect_defs(tree, f.path)
        defs_by_file[f.path] = defs
        for d in defs:
            by_id[d.node_id] = d
            bare.setdefault(d.qualname.split(".")[-1], []).append(d)

    def resolve(
        name: str, file: str, class_prefix: str,
        from_imports: dict[str, tuple[str, str]], module_imports: dict[str, str],
    ) -> str | None:
        # self.x() inside a class resolves only within that class
        if class_prefix:
            candidate = f"{file}:{class_prefix}{name}"
            if candidate in by_id:
                return candidate
        # same file: exact qualname first, then a unique endswith match
        same_file = defs_by_file.get(file, [])
        for d in same_file:
            if d.qualname == name:
                return d.node_id
        tail = [d for d in same_file if "." not in name and d.qualname.endswith(f".{name}")]
        if len(tail) == 1:
            return tail[0].node_id
        # an explicit `from x import name [as alias]` pulls in that top-level def
        imported = from_imports.get(name)
        if imported:
            target, original_name = imported
            for d in defs_by_file.get(target, []):
                if d.qualname == original_name:
                    return d.node_id
        # direct module bindings are not bare-name callables on their own
        if name in module_imports:
            return None
        # last resort: exactly one project-wide definition of the bare name
        candidates = bare.get(name, [])
        if len(candidates) == 1:
            return candidates[0].node_id
        return None

    def resolve_member(
        local: str, attr: str,
        from_imports: dict[str, tuple[str, str]], module_imports: dict[str, str],
    ) -> str | None:
        imported = from_imports.get(local)
        if imported:
            target, class_name = imported
            wanted = f"{class_name}.{attr}"
            for d in defs_by_file.get(target, []):
                if d.qualname == wanted:
                    return d.node_id
        target = module_imports.get(local)
        if target:
            for d in defs_by_file.get(target, []):
                if d.qualname == attr:
                    return d.node_id
        return None

    edges: dict[str, set[str]] = {}
    for f in py_files:
        tree = trees.get(f.path)
        if tree is None:
            continue
        from_imports, module_imports = _import_bindings(tree, f.path, path_set, py_src_index)
        for d in defs_by_file.get(f.path, []):
            class_prefix = ""
            if "." in d.qualname:
                class_prefix = d.qualname.rsplit(".", 1)[0] + "."
            for node in ast.walk(d.node):
                if not isinstance(node, ast.Call):
                    continue
                target: str | None = None
                if isinstance(node.func, ast.Name):
                    target = resolve(
                        node.func.id, f.path, class_prefix, from_imports, module_imports,
                    )
                elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                    receiver = node.func.value.id
                    if receiver == "self":
                        target = resolve(
                            node.func.attr, f.path, class_prefix, from_imports, module_imports,
                        )
                    else:
                        target = resolve_member(
                            receiver, node.func.attr, from_imports, module_imports,
                        )
                if target and (include_self or target != d.node_id):
                    edges.setdefault(d.node_id, set()).add(target)

    if not cap:
        return edges, set(by_id)

    # cap by degree so the render stays a map, not a hairball
    degree: dict[str, int] = {}
    for src, dsts in edges.items():
        degree[src] = degree.get(src, 0) + len(dsts)
        for dst in dsts:
            degree[dst] = degree.get(dst, 0) + 1
    keep = {n for n, _ in sorted(degree.items(), key=lambda kv: -kv[1])[:MAX_NODES]}
    pruned: dict[str, set[str]] = {}
    budget = MAX_EDGES
    for src in sorted(edges, key=lambda s: -degree.get(s, 0)):
        if src not in keep:
            continue
        dsts = [d for d in sorted(edges[src]) if d in keep]
        pruned[src] = set(dsts[: max(budget, 0)])
        budget -= len(pruned[src])
        if budget <= 0:
            break
    return {s: ds for s, ds in pruned.items() if ds}, set(by_id)


def build_call_edges(
    project: ProjectContext, *, cap: bool = True, include_self: bool = False,
) -> dict[str, set[str]]:
    """Return caller node id -> set of callee node ids for Python files."""
    return build_call_graph(project, cap=cap, include_self=include_self)[0]


def match_call_nodes(nodes: set[str], symbol: str) -> list[str]:
    """Match a qualified node, unique short name, or unique method name."""
    matches = [node for node in nodes if node == symbol]
    if not matches and ":" not in symbol:
        matches = [node for node in nodes if node.split(":", 1)[1] == symbol]
        if not matches:
            matches = [node for node in nodes if node.rsplit(".", 1)[-1] == symbol]
    return matches


def transitive_callers(
    edges: dict[str, set[str]], target: str, *, max_depth: int | None = None,
) -> list[tuple[str, list[str]]]:
    """Return callers that reach target through calls, nearest first.

    Each caller comes with one shortest witness path that starts at the caller
    and ends at target. Ties pick the alphabetically first next hop, cycles
    are traversed once, and target itself is never returned.
    """
    graph = nx.DiGraph()
    graph.add_node(target)
    graph.add_edges_from(
        (caller, callee) for caller, callees in edges.items() for callee in callees
    )
    paths = shortest_paths_to_target(graph, [target], max_depth=max_depth)
    callers = [(node, path) for node, path in paths.items() if node != target]
    return sorted(callers, key=lambda item: (len(item[1]), item[0]))


def transitive_callees(
    edges: dict[str, set[str]], source: str, *, max_depth: int | None = None,
) -> list[tuple[str, list[str]]]:
    """Return callees reachable from source through calls, nearest first.

    Each callee comes with one shortest witness path from source to that
    callee. Ties keep the same alphabetical next-hop rule as callers, cycles
    are traversed once, and source itself is never returned.
    """
    reverse_edges: dict[str, set[str]] = {}
    for caller, callees in edges.items():
        for callee in callees:
            reverse_edges.setdefault(callee, set()).add(caller)
    chains = transitive_callers(reverse_edges, source, max_depth=max_depth)
    return [(callee, list(reversed(path))) for callee, path in chains]


def _mermaid_id(node_id: str) -> str:
    return "n_" + "".join(ch if ch.isalnum() else "_" for ch in node_id)


def to_mermaid(edges: dict[str, set[str]]) -> str:
    """Render the call graph as a Mermaid left-to-right flowchart."""
    if not edges:
        return ""
    lines = ["graph LR"]
    seen: set[str] = set()
    for src in sorted(edges):
        for dst in sorted(edges[src]):
            for nid in (src, dst):
                if nid not in seen:
                    seen.add(nid)
                    short = nid.split(":", 1)[1] if ":" in nid else nid
                    lines.append(f'    {_mermaid_id(nid)}["{short}"]')
            lines.append(f"    {_mermaid_id(src)} --> {_mermaid_id(dst)}")
    return "\n".join(lines) + "\n"
