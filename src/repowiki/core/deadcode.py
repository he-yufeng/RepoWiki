"""Conservative Python dead-code candidates from static name references.

Only top-level functions and classes in non-test Python files are candidates.
A name counts as used when it appears anywhere outside its own definition in
any parsed Python file: calls, imports, annotations, attribute access, and
``__all__`` exports all count. Decorated definitions count as used because
decorators commonly register handlers at import time, and test definitions
are never candidates. Dynamic lookup, plugin entry-point configuration and
framework conventions are not followed, so this is a review shortlist rather
than proof that code is dead.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext
from .testmap import is_test_path


@dataclass(frozen=True)
class DeadCodeDefinition:
    """One top-level Python definition with its source range."""

    path: str
    name: str
    kind: str
    line: int
    end_line: int
    decorated: bool = False


@dataclass
class DeadCodeReport:
    """Top-level definitions and the conservative unreferenced subset."""

    python_files: int = 0
    definitions: list[DeadCodeDefinition] = field(default_factory=list)
    unreferenced: list[DeadCodeDefinition] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _string_list(node: ast.AST | None) -> list[str]:
    if not isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return []
    return [
        item.value
        for item in node.elts
        if isinstance(item, ast.Constant) and isinstance(item.value, str)
    ]


def _add_reference(
    references: dict[str, list[tuple[str, int]]], name: str, path: str, line: int
) -> None:
    if name and name != "*":
        references.setdefault(name, []).append((path, line))


def _collect_references(
    tree: ast.Module, path: str, references: dict[str, list[tuple[str, int]]]
) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            _add_reference(references, node.id, path, node.lineno)
        elif isinstance(node, ast.Attribute):
            _add_reference(references, node.attr, path, node.lineno)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                _add_reference(references, alias.name, path, node.lineno)
                if alias.asname:
                    _add_reference(references, alias.asname, path, node.lineno)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                _add_reference(references, alias.name, path, node.lineno)
                if alias.asname:
                    _add_reference(references, alias.asname, path, node.lineno)

    for node in tree.body:
        value = None
        if isinstance(node, ast.Assign):
            if any(isinstance(item, ast.Name) and item.id == "__all__" for item in node.targets):
                value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "__all__":
            value = node.value
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == "__all__":
            value = node.value
        if value is not None:
            for name in _string_list(value):
                _add_reference(references, name, path, node.lineno)


def build_dead_code_report(project: ProjectContext) -> DeadCodeReport:
    """Find top-level Python definitions with no static references elsewhere."""
    report = DeadCodeReport()
    references: dict[str, list[tuple[str, int]]] = {}

    for file in sorted(project.files, key=lambda item: item.path):
        if file.language != "python":
            continue
        report.python_files += 1
        path = _posix(file.path)
        try:
            tree = ast.parse(file.content or file.preview or "")
        except (SyntaxError, ValueError, MemoryError) as exc:
            message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
            report.parse_errors.append({"path": path, "error": message})
            continue

        _collect_references(tree, path, references)
        if is_test_path(file.path):
            continue
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if node.name.startswith("__") and node.name.endswith("__"):
                continue
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            report.definitions.append(
                DeadCodeDefinition(
                    path=path,
                    name=node.name,
                    kind=kind,
                    line=node.lineno,
                    end_line=node.end_lineno or node.lineno,
                    decorated=bool(node.decorator_list),
                )
            )

    for definition in report.definitions:
        if definition.decorated:
            continue
        references_to_name = references.get(definition.name, [])
        if any(
            not (
                ref_path == definition.path
                and definition.line <= ref_line <= definition.end_line
            )
            for ref_path, ref_line in references_to_name
        ):
            continue
        report.unreferenced.append(definition)

    report.unreferenced.sort(key=lambda item: (item.path, item.line, item.name))
    return report


def serialize_dead_code(report: DeadCodeReport, root: str) -> dict:
    """JSON-ready report shared by the CLI and the web API."""
    return {
        "root": root,
        "unreferenced": [
            {
                "path": item.path,
                "name": item.name,
                "kind": item.kind,
                "line": item.line,
                "end_line": item.end_line,
            }
            for item in report.unreferenced
        ],
        "counts": {
            "python_files": report.python_files,
            "definitions": len(report.definitions),
            "unreferenced": len(report.unreferenced),
            "parse_errors": len(report.parse_errors),
        },
        "parse_errors": report.parse_errors,
    }
