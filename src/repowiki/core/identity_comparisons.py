"""Static audit of ``is`` / ``is not`` comparisons with literals.

Zero LLM calls: parse scanned Python files with ``ast`` and flag identity
comparisons where either side is a literal other than ``None`` or a boolean.
The language only guarantees identity for singletons, so comparing values
with ``is`` usually checks the wrong thing. The audit is a review shortlist:
runtime aliasing and objects that intentionally override identity are not
modelled.
"""

from __future__ import annotations

import ast
import os
import warnings
from dataclasses import dataclass, field

from .models import ProjectContext

_KINDS = ("string", "bytes", "number", "container", "constant")
_OPERATORS = {ast.Is: "is", ast.IsNot: "is not"}


@dataclass(frozen=True)
class IdentityComparisonFinding:
    path: str
    line: int
    column: int
    operator: str
    kind: str


@dataclass
class IdentityComparisonReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[IdentityComparisonFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _python_error_line(error: SyntaxError) -> int:
    return error.lineno if isinstance(error.lineno, int) and error.lineno > 0 else 1


def _literal_kind(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant):
        value = node.value
        if value is None or type(value) is bool:
            return None
        if isinstance(value, str):
            return "string"
        if isinstance(value, bytes):
            return "bytes"
        if isinstance(value, (int, float, complex)):
            return "number"
        return "constant"
    if isinstance(node, ast.JoinedStr):
        return "string"
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return "container"
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, (ast.USub, ast.UAdd))
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) in (int, float, complex)
    ):
        return "number"
    return None


def _identity_comparisons(tree: ast.AST) -> list[tuple[int, int, str, str]]:
    findings: list[tuple[int, int, str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        left = node.left
        for op, right in zip(node.ops, node.comparators):
            if isinstance(op, (ast.Is, ast.IsNot)):
                kind = _literal_kind(left) or _literal_kind(right)
                if kind is not None:
                    findings.append(
                        (node.lineno, node.col_offset + 1, _OPERATORS[type(op)], kind)
                    )
            left = right
    return findings


def build_identity_comparison_report(project: ProjectContext) -> IdentityComparisonReport:
    """Find Python identity comparisons against non-singleton literals."""
    py_files = [file for file in project.files if file.language == "python"]
    report = IdentityComparisonReport(python_files=len(py_files))
    for file in sorted(py_files, key=lambda item: item.path):
        content = file.content or file.preview or ""
        path = file.path.replace(os.sep, "/")
        if not content:
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(content, filename=path)
        except (SyntaxError, ValueError, MemoryError) as exc:
            report.parse_errors.append({
                "path": path,
                "line": _python_error_line(exc) if isinstance(exc, SyntaxError) else 1,
                "error": "invalid Python syntax",
            })
            continue
        report.files_analyzed += 1
        for line, column, operator, kind in _identity_comparisons(tree):
            report.findings.append(
                IdentityComparisonFinding(
                    path=path, line=line, column=column, operator=operator, kind=kind
                )
            )
    report.findings.sort(
        key=lambda entry: (entry.path, entry.line, entry.column, entry.operator, entry.kind)
    )
    return report


def serialize_identity_comparisons(report: IdentityComparisonReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    kind_counts = {kind: 0 for kind in _KINDS}
    for finding in report.findings:
        kind_counts[finding.kind] = kind_counts.get(finding.kind, 0) + 1
    return {
        "root": root,
        "counts": {
            "python_files": report.python_files,
            "files_analyzed": report.files_analyzed,
            "findings": len(report.findings),
            "kinds": kind_counts,
            "parse_errors": len(report.parse_errors),
        },
        "findings": [
            {
                "path": entry.path,
                "line": entry.line,
                "column": entry.column,
                "operator": entry.operator,
                "kind": entry.kind,
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Flags is / is not comparisons where either side is a literal other "
            "than None or a bool, including strings, bytes, numbers, containers "
            "and f-strings. Literal syntax and chained comparisons are covered; "
            "runtime aliasing and custom identity semantics are not modelled. "
            "Findings are a review shortlist, not a runtime proof."
        ),
    }
