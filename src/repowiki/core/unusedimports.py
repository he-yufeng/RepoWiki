"""Conservative Python unused-import candidates from static name loads.

Only explicit imports in regular modules are candidates. Package initializers,
star-import modules and imports inside ``try`` blocks are skipped because they
often implement re-exports or optional dependencies. Names loaded anywhere in
the module, including string literals used by forward annotations, count as
uses. Shadowing and dynamic lookup are not modelled, so this is a review
shortlist rather than proof that an import can be removed.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class UnusedImport:
    """One imported local binding with no static name load."""

    path: str
    name: str
    source: str
    kind: str
    line: int


@dataclass
class UnusedImportReport:
    """Explicit import bindings and the unused subset."""

    python_files: int = 0
    imports: int = 0
    unused: list[UnusedImport] = field(default_factory=list)
    skipped_files: int = 0
    parse_errors: list[dict] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return self.skipped_files > 0 or bool(self.parse_errors)


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _inside_try(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, ast.Try):
            return True
        current = parents.get(current)
    return False


def _candidate_imports(tree: ast.Module, path: str) -> list[UnusedImport]:
    parents = {
        child: node
        for node in ast.walk(tree)
        for child in ast.iter_child_nodes(node)
    }
    candidates = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if _inside_try(node, parents):
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        for alias in node.names:
            if isinstance(node, ast.Import):
                name = alias.asname or alias.name.split(".")[0]
                kind = "import"
            else:
                name = alias.asname or alias.name
                kind = "from"
            candidates.append(
                UnusedImport(
                    path=path,
                    name=name,
                    source=ast.unparse(node),
                    kind=kind,
                    line=node.lineno,
                )
            )
    return candidates


def build_unused_import_report(project: ProjectContext) -> UnusedImportReport:
    """Find imported local bindings without a static name load in their module."""
    report = UnusedImportReport()
    word = re.compile(r"[A-Za-z_]\w*")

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

        if path.rsplit("/", 1)[-1] == "__init__.py":
            report.skipped_files += 1
            continue
        if any(
            isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names)
            for node in ast.walk(tree)
        ):
            report.skipped_files += 1
            continue

        candidates = _candidate_imports(tree, path)
        report.imports += len(candidates)
        used = {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                used.update(word.findall(node.value))
        report.unused.extend(item for item in candidates if item.name not in used)

    report.unused.sort(key=lambda item: (item.path, item.line, item.name))
    return report


def serialize_unused_imports(report: UnusedImportReport, root: str) -> dict:
    """JSON-ready report shared by the CLI and the web API."""
    return {
        "root": root,
        "unused": [
            {
                "path": item.path,
                "name": item.name,
                "source": item.source,
                "kind": item.kind,
                "line": item.line,
            }
            for item in report.unused
        ],
        "counts": {
            "python_files": report.python_files,
            "imports": report.imports,
            "unused": len(report.unused),
            "skipped_files": report.skipped_files,
            "parse_errors": len(report.parse_errors),
        },
        "parse_errors": report.parse_errors,
    }
