"""Conservative checks that literal ``__all__`` exports exist in their module.

Only literal list, tuple, set or concatenation assignments to ``__all__`` are
checked. Names bound anywhere at module scope count as defined, including
imports for re-exports and names assigned inside module-level ``if`` or
``try`` blocks. Dynamic ``__all__`` expressions are skipped because their
values are not known statically.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class ExportViolation:
    """One name listed in ``__all__`` with no matching module-level binding."""

    path: str
    name: str
    line: int


@dataclass
class ExportReport:
    """Python files scanned, literal ``__all__`` lists checked and violations."""

    python_files: int = 0
    modules_checked: int = 0
    violations: list[ExportViolation] = field(default_factory=list)
    dynamic_all_skipped: int = 0
    skipped_files: int = 0
    parse_errors: list[dict] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return self.skipped_files > 0 or bool(self.parse_errors)


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _string_list(node: ast.AST) -> list[str] | None:
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values = []
        for element in node.elts:
            if isinstance(element, ast.Constant) and isinstance(element.value, str):
                values.append(element.value)
            else:
                return None
        return values
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _string_list(node.left)
        right = _string_list(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def _target_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        names: list[str] = []
        for element in node.elts:
            names.extend(_target_names(element))
        return names
    if isinstance(node, ast.Starred):
        return _target_names(node.value)
    return []


def _scan_module(tree: ast.Module) -> tuple[set[str], list[tuple[int, list[str] | None]]]:
    defined: set[str] = set()
    all_assignments: list[tuple[int, list[str] | None]] = []

    def visit_statements(statements: list[ast.stmt]) -> None:
        for node in statements:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defined.add(node.name)
                continue
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    for name in _target_names(target):
                        if name == "__all__":
                            all_assignments.append((node.lineno, _string_list(node.value)))
                        else:
                            defined.add(name)
                continue
            if isinstance(node, ast.AnnAssign):
                for name in _target_names(node.target):
                    if name == "__all__":
                        all_assignments.append((node.lineno, _string_list(node.value) if node.value else None))
                    else:
                        defined.add(name)
                continue
            if isinstance(node, ast.AugAssign):
                if isinstance(node.target, ast.Name):
                    defined.add(node.target.id)
                continue
            if isinstance(node, ast.Import):
                for alias in node.names:
                    defined.add(alias.asname or alias.name.split(".")[0])
                continue
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name != "*":
                        defined.add(alias.asname or alias.name)
                continue
            if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)):
                if isinstance(node, (ast.For, ast.AsyncFor)):
                    defined.update(_target_names(node.target))
                visit_statements(node.body)
                visit_statements(node.orelse)
                continue
            if isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        defined.update(_target_names(item.optional_vars))
                visit_statements(node.body)
                continue
            if isinstance(node, ast.Try):
                visit_statements(node.body)
                for handler in node.handlers:
                    if handler.name:
                        defined.add(handler.name)
                    visit_statements(handler.body)
                visit_statements(node.orelse)
                visit_statements(node.finalbody)
                continue

    visit_statements(tree.body)
    return defined, all_assignments


def build_check_exports_report(project: ProjectContext) -> ExportReport:
    """Report literal ``__all__`` entries that have no module-level binding."""
    report = ExportReport()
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

        defined, all_assignments = _scan_module(tree)
        if not all_assignments:
            continue
        line, exported = all_assignments[-1]
        if exported is None:
            report.dynamic_all_skipped += 1
            continue
        report.modules_checked += 1
        seen: set[str] = set()
        for name in exported:
            if name in defined or name in seen:
                continue
            seen.add(name)
            report.violations.append(ExportViolation(path=path, name=name, line=line))

    report.violations.sort(key=lambda item: (item.path, item.line, item.name))
    return report


def serialize_exports(report: ExportReport, root: str) -> dict:
    """JSON-ready report shared by the CLI and the web API."""
    return {
        "root": root,
        "violations": [
            {"path": item.path, "name": item.name, "line": item.line}
            for item in report.violations
        ],
        "counts": {
            "python_files": report.python_files,
            "modules_checked": report.modules_checked,
            "violations": len(report.violations),
            "dynamic_all_skipped": report.dynamic_all_skipped,
            "parse_errors": len(report.parse_errors),
        },
        "parse_errors": report.parse_errors,
        "notes": (
            "Static __all__ checks only; literal lists are inspected, dynamic __all__ "
            "expressions are skipped, and names bound at module scope including imports "
            "count as defined. Runtime star imports and dynamic getattr are not followed."
        ),
    }
