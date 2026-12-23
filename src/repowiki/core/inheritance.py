"""Static Python class-inheritance relations from the scanned AST.

A base expression resolves to another scanned class only when it can be tied
statically: a class in the same file, a name brought in by
`from module import Name` whose module resolves inside the tree, or a
module-qualified name whose module resolves inside the tree. Third-party
bases, bases built at runtime and patching are counted as unresolved and
never guessed.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from .graph import _build_python_src_index, _resolve_import
from .models import ProjectContext


@dataclass
class InheritanceClass:
    path: str
    name: str
    qualified_name: str
    line: int
    bases: list[str] = field(default_factory=list)
    resolved_bases: list[str] = field(default_factory=list)
    unresolved_bases: list[str] = field(default_factory=list)

    @property
    def node_id(self) -> str:
        return f"{self.path}:{self.qualified_name}"


@dataclass
class InheritanceReport:
    python_files: int = 0
    classes: list[InheritanceClass] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _collect_class_nodes(tree: ast.Module) -> list[tuple[ast.ClassDef, str]]:
    """Class definitions with their dotted class-in-class qualified name."""
    found: list[tuple[ast.ClassDef, str]] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # a class inside a function is not reachable as a module attribute
                continue
            if isinstance(child, ast.ClassDef):
                qualified = f"{prefix}{child.name}"
                found.append((child, qualified))
                walk(child, f"{qualified}.")
            else:
                walk(child, prefix)

    walk(tree, "")
    return found


def _import_maps(
    tree: ast.Module,
    path: str,
    path_set: set[str],
    py_src_index: dict[str, str | None],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    """Names and module aliases a file imports from inside the scanned tree."""
    names: dict[str, tuple[str, str]] = {}
    modules: dict[str, str] = {}

    def resolve(spec: str) -> str | None:
        if not spec:
            return None
        return _resolve_import(spec, path, "python", path_set, py_src_index=py_src_index)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = resolve(alias.name)
                if alias.asname:
                    if target:
                        modules[alias.asname] = target
                else:
                    head = alias.name.split(".")[0]
                    head_target = resolve(head)
                    if head_target:
                        modules.setdefault(head, head_target)
        elif isinstance(node, ast.ImportFrom):
            base_spec = "." * node.level + (node.module or "")
            base_target = resolve(base_spec)
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                if base_target:
                    names[local] = (base_target, alias.name)
                if base_spec.endswith("."):
                    sub_spec = base_spec + alias.name
                elif base_spec:
                    sub_spec = f"{base_spec}.{alias.name}"
                else:
                    sub_spec = alias.name
                sub_target = resolve(sub_spec)
                if sub_target:
                    modules[local] = sub_target
    return names, modules


def _find_class(
    by_file: dict[str, dict[str, list[InheritanceClass]]], path: str, name: str,
) -> InheritanceClass | None:
    candidates = by_file.get(path, {}).get(name)
    if not candidates:
        return None
    return sorted(candidates, key=lambda item: item.line)[0]


def build_inheritance_report(project: ProjectContext) -> InheritanceReport:
    py_files = [f for f in project.files if f.language == "python"]
    path_set = {f.path for f in project.files}
    py_src_index = _build_python_src_index(path_set)
    report = InheritanceReport(python_files=len(py_files))

    parsed: list[tuple[str, ast.Module]] = []
    for file in py_files:
        path = file.path.replace("\\", "/")
        try:
            tree = ast.parse(file.content or file.preview or "", filename=path)
        except (SyntaxError, ValueError, MemoryError) as exc:
            report.parse_errors.append({
                "path": path,
                "line": getattr(exc, "lineno", None) or 1,
                "error": "invalid Python syntax",
            })
            continue
        parsed.append((path, tree))

    by_file: dict[str, dict[str, list[InheritanceClass]]] = {}
    entries: list[tuple[str, ast.ClassDef, InheritanceClass]] = []
    for path, tree in parsed:
        for node, qualified in _collect_class_nodes(tree):
            entry = InheritanceClass(
                path=path,
                name=node.name,
                qualified_name=qualified,
                line=node.lineno,
                bases=[ast.unparse(base) for base in node.bases],
            )
            report.classes.append(entry)
            entries.append((path, node, entry))
            by_file.setdefault(path, {}).setdefault(node.name, []).append(entry)

    trees = {path: tree for path, tree in parsed}
    import_maps = {
        path: _import_maps(trees[path], path, path_set, py_src_index) for path in trees
    }
    for path, node, entry in entries:
        names, modules = import_maps[path]
        for base_node, raw in zip(node.bases, entry.bases):
            target: InheritanceClass | None = None
            if isinstance(base_node, ast.Name):
                target = _find_class(by_file, path, base_node.id)
                if target is None and base_node.id in names:
                    imported_file, imported_name = names[base_node.id]
                    target = _find_class(by_file, imported_file, imported_name)
            elif isinstance(base_node, ast.Attribute):
                module_expr = ast.unparse(base_node.value)
                module_file = modules.get(module_expr)
                if module_file is None:
                    module_file = _resolve_import(
                        module_expr, path, "python", path_set, py_src_index=py_src_index,
                    )
                if module_file:
                    target = _find_class(by_file, module_file, base_node.attr)
            if target is None:
                entry.unresolved_bases.append(raw)
            else:
                entry.resolved_bases.append(target.node_id)

    return report


def serialize_inheritance(report: InheritanceReport, root: str) -> dict:
    classes = [
        {
            "path": entry.path,
            "name": entry.name,
            "qualified_name": entry.qualified_name,
            "line": entry.line,
            "bases": entry.bases,
            "resolved_bases": entry.resolved_bases,
            "unresolved_bases": entry.unresolved_bases,
        }
        for entry in report.classes
    ]
    return {
        "root": root,
        "classes": classes,
        "counts": {
            "python_files": report.python_files,
            "classes": len(classes),
            "resolved_bases": sum(len(entry["resolved_bases"]) for entry in classes),
            "unresolved_bases": sum(len(entry["unresolved_bases"]) for entry in classes),
            "parse_errors": len(report.parse_errors),
        },
        "parse_errors": report.parse_errors,
        "notes": (
            "Static AST only. A base resolves when it names a class in the same file, "
            "comes from an explicit import that resolves inside the scanned tree, or "
            "uses a module-qualified name whose module resolves inside the tree. "
            "Third-party bases, dynamically built bases and runtime patching are not resolved."
        ),
    }
