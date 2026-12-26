"""Docstring coverage for public Python modules and definitions.

Zero LLM calls: parse each scanned Python file with ``ast`` and check for a
non-empty docstring on the module, public top-level functions and classes,
and public methods directly inside those classes. Private names (starting
with an underscore), nested functions, nested classes and non-Python files
are outside this view. Parse failures are reported, never silently counted
as missing documentation.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class MissingDocstring:
    path: str
    kind: str
    name: str
    line: int


@dataclass
class DocstringReport:
    python_files: int = 0
    files_analyzed: int = 0
    modules_documented: int = 0
    definitions: int = 0
    definitions_documented: int = 0
    missing: list[MissingDocstring] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _has_docstring(node: ast.AST) -> bool:
    doc = ast.get_docstring(node)
    return bool(doc and doc.strip())


def _collect_file(
    tree: ast.Module, path: str, report: DocstringReport
) -> None:
    report.files_analyzed += 1
    if _has_docstring(tree):
        report.modules_documented += 1
    else:
        report.missing.append(MissingDocstring(path=path, kind="module", name=path, line=1))

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("_"):
                continue
            report.definitions += 1
            if _has_docstring(node):
                report.definitions_documented += 1
            else:
                report.missing.append(
                    MissingDocstring(path=path, kind="function", name=node.name, line=node.lineno)
                )
        elif isinstance(node, ast.ClassDef):
            if node.name.startswith("_"):
                continue
            report.definitions += 1
            if _has_docstring(node):
                report.definitions_documented += 1
            else:
                report.missing.append(
                    MissingDocstring(path=path, kind="class", name=node.name, line=node.lineno)
                )
            for member in node.body:
                if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if member.name.startswith("_"):
                    continue
                report.definitions += 1
                qualified = f"{node.name}.{member.name}"
                if _has_docstring(member):
                    report.definitions_documented += 1
                else:
                    report.missing.append(
                        MissingDocstring(
                            path=path, kind="method", name=qualified, line=member.lineno
                        )
                    )


def build_docstring_report(project: ProjectContext) -> DocstringReport:
    """Measure docstring coverage across the scanned Python files."""
    py_files = [file for file in project.files if file.language == "python"]
    report = DocstringReport(python_files=len(py_files))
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
    report.missing.sort(key=lambda entry: (entry.path, entry.line, entry.kind, entry.name))
    return report


def serialize_docstrings(report: DocstringReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    total = report.files_analyzed + report.definitions
    documented = report.modules_documented + report.definitions_documented
    coverage = round(documented / total, 4) if total else 1.0
    counts = {
        "python_files": report.python_files,
        "files_analyzed": report.files_analyzed,
        "modules_documented": report.modules_documented,
        "modules_missing": report.files_analyzed - report.modules_documented,
        "definitions": report.definitions,
        "definitions_documented": report.definitions_documented,
        "total": total,
        "documented": documented,
        "missing": len(report.missing),
        "coverage": coverage,
        "parse_errors": len(report.parse_errors),
    }
    return {
        "root": root,
        "counts": counts,
        "missing": [
            {
                "path": entry.path,
                "kind": entry.kind,
                "name": entry.name,
                "line": entry.line,
            }
            for entry in report.missing
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Public top-level functions and classes plus public methods count; names starting "
            "with an underscore, nested functions, nested classes and non-Python files are "
            "skipped. Static AST presence only, not documentation quality."
        ),
    }
