"""Static Python type-annotation coverage for functions and methods.

Zero LLM calls: parse scanned Python files with ``ast`` and count annotated
parameters and return values on every function and method definition, including
nested functions and private names. The first ``self`` or ``cls`` parameter of
a method is an implicit receiver and is not counted; lambdas cannot carry
annotations and are skipped. Parse failures are reported, never treated as
unannotated code.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class MissingAnnotation:
    path: str
    kind: str
    name: str
    line: int
    missing_parameters: tuple[str, ...]
    missing_return: bool


@dataclass
class AnnotationReport:
    python_files: int = 0
    files_analyzed: int = 0
    functions: int = 0
    fully_annotated: int = 0
    parameters: int = 0
    annotated_parameters: int = 0
    returns: int = 0
    annotated_returns: int = 0
    missing: list[MissingAnnotation] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _parents(tree: ast.Module) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _definition_context(
    node: ast.FunctionDef | ast.AsyncFunctionDef, parents: dict[ast.AST, ast.AST]
) -> tuple[str, str]:
    parts = [node.name]
    parent = parents.get(node)
    nearest_scope = parent
    while nearest_scope is not None and not isinstance(
        nearest_scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    ):
        nearest_scope = parents.get(nearest_scope)
    while parent is not None:
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            parts.append(parent.name)
        parent = parents.get(parent)
    kind = "method" if isinstance(nearest_scope, ast.ClassDef) else "function"
    return kind, ".".join(reversed(parts))


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef, kind: str) -> list[ast.arg]:
    arguments = node.args
    parameters = [*arguments.posonlyargs, *arguments.args]
    if arguments.vararg is not None:
        parameters.append(arguments.vararg)
    parameters.extend(arguments.kwonlyargs)
    if arguments.kwarg is not None:
        parameters.append(arguments.kwarg)
    if kind == "method" and parameters and parameters[0].arg in ("self", "cls"):
        parameters = parameters[1:]
    return parameters


def _collect_file(tree: ast.Module, path: str, report: AnnotationReport) -> None:
    report.files_analyzed += 1
    parents = _parents(tree)
    nodes = sorted(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ),
        key=lambda node: (node.lineno, node.col_offset, node.name),
    )
    for node in nodes:
        kind, name = _definition_context(node, parents)
        parameters = _parameters(node, kind)
        missing_parameters = tuple(
            argument.arg for argument in parameters if argument.annotation is None
        )
        annotated_parameters = len(parameters) - len(missing_parameters)
        missing_return = node.returns is None
        report.functions += 1
        report.parameters += len(parameters)
        report.annotated_parameters += annotated_parameters
        report.returns += 1
        report.annotated_returns += 0 if missing_return else 1
        if not missing_parameters and not missing_return:
            report.fully_annotated += 1
        else:
            report.missing.append(
                MissingAnnotation(
                    path=path,
                    kind=kind,
                    name=name,
                    line=node.lineno,
                    missing_parameters=missing_parameters,
                    missing_return=missing_return,
                )
            )


def build_annotation_report(project: ProjectContext) -> AnnotationReport:
    """Measure annotation coverage across the scanned Python files."""
    py_files = [file for file in project.files if file.language == "python"]
    report = AnnotationReport(python_files=len(py_files))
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


def serialize_annotations(report: AnnotationReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    total = report.parameters + report.returns
    annotated = report.annotated_parameters + report.annotated_returns
    coverage = round(annotated / total, 4) if total else 1.0
    counts = {
        "python_files": report.python_files,
        "files_analyzed": report.files_analyzed,
        "functions": report.functions,
        "fully_annotated": report.fully_annotated,
        "parameters": report.parameters,
        "annotated_parameters": report.annotated_parameters,
        "returns": report.returns,
        "annotated_returns": report.annotated_returns,
        "total": total,
        "annotated": annotated,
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
                "missing_parameters": list(entry.missing_parameters),
                "missing_return": entry.missing_return,
            }
            for entry in report.missing
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "All Python function and method definitions, including nested functions and "
            "private names, count; the first self or cls parameter of a method and lambdas "
            "are skipped. Static AST presence only, not type-checking correctness."
        ),
    }
