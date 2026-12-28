"""Static audit of Python exception handlers.

Zero LLM calls: parse scanned Python files with ``ast`` and flag handlers that
are bare, catch Exception or BaseException explicitly, or do nothing but pass.
Exception names use the source spelling without resolving aliases, and only a
handler body made entirely of pass statements counts as pass-only.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class ExceptionFinding:
    path: str
    line: int
    exception: str | None
    kinds: tuple[str, ...]


@dataclass
class ExceptionReport:
    python_files: int = 0
    files_analyzed: int = 0
    handlers: int = 0
    findings: list[ExceptionFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _exception_names(node: ast.expr) -> set[str]:
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    if isinstance(node, ast.Tuple):
        names: set[str] = set()
        for element in node.elts:
            names.update(_exception_names(element))
        return names
    return set()


def _handler_nodes(tree: ast.Module) -> list[ast.ExceptHandler]:
    try_types: tuple[type[ast.AST], ...] = (ast.Try,)
    if hasattr(ast, "TryStar"):
        try_types += (ast.TryStar,)
    handlers: list[ast.ExceptHandler] = []
    for node in ast.walk(tree):
        if isinstance(node, try_types):
            handlers.extend(node.handlers)
    handlers.sort(key=lambda node: (node.lineno, node.col_offset))
    return handlers


def _collect_file(tree: ast.Module, path: str, report: ExceptionReport) -> None:
    report.files_analyzed += 1
    for handler in _handler_nodes(tree):
        report.handlers += 1
        kinds: list[str] = []
        exception = None
        if handler.type is None:
            kinds.append("bare")
        else:
            exception = ast.unparse(handler.type)
            if _exception_names(handler.type) & {"Exception", "BaseException"}:
                kinds.append("broad")
        if all(isinstance(statement, ast.Pass) for statement in handler.body):
            kinds.append("pass-only")
        if kinds:
            report.findings.append(
                ExceptionFinding(
                    path=path,
                    line=handler.lineno,
                    exception=exception,
                    kinds=tuple(kinds),
                )
            )


def build_exception_report(project: ProjectContext) -> ExceptionReport:
    """Audit exception handlers across the scanned Python files."""
    py_files = [file for file in project.files if file.language == "python"]
    report = ExceptionReport(python_files=len(py_files))
    for file in sorted(py_files, key=lambda item: item.path):
        path = file.path.replace(os.sep, "/")
        try:
            tree = ast.parse(file.content or file.preview or "", filename=path)
        except (SyntaxError, ValueError, MemoryError) as exc:
            report.parse_errors.append({
                "path": path,
                "line": getattr(exc, "lineno", None) or 1,
                "error": "invalid Python syntax",
            })
            continue
        _collect_file(tree, path, report)
    report.findings.sort(key=lambda entry: (entry.path, entry.line))
    return report


def serialize_exceptions(report: ExceptionReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    counts = {
        "python_files": report.python_files,
        "files_analyzed": report.files_analyzed,
        "handlers": report.handlers,
        "flagged": len(report.findings),
        "bare": sum("bare" in entry.kinds for entry in report.findings),
        "broad": sum("broad" in entry.kinds for entry in report.findings),
        "pass_only": sum("pass-only" in entry.kinds for entry in report.findings),
        "parse_errors": len(report.parse_errors),
    }
    return {
        "root": root,
        "counts": counts,
        "findings": [
            {
                "path": entry.path,
                "line": entry.line,
                "exception": entry.exception,
                "kinds": list(entry.kinds),
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Every except handler in scanned Python files counts. Bare means no exception "
            "type; broad means the written type includes Exception or BaseException; "
            "pass-only means the handler body is only pass statements. Exception aliases, "
            "control flow and nested-function raises are not resolved."
        ),
    }
