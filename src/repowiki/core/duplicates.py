"""Cross-file duplicate Python function bodies from the scanned AST."""

from __future__ import annotations

import ast
import hashlib
import os
from dataclasses import dataclass, field

from .models import ProjectContext
from .symbols import _function_signature


@dataclass
class FunctionOccurrence:
    path: str
    name: str
    qualified_name: str
    kind: str
    signature: str
    line: int
    end_line: int
    lines: int
    is_async: bool
    fingerprint: str = ""


@dataclass
class DuplicateReport:
    python_files: int = 0
    functions: list[FunctionOccurrence] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _body_without_docstring(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    body = list(node.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        body.pop(0)
    return body


class _FunctionCollector(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.stack: list[tuple[str, str]] = []
        self.entries: list[FunctionOccurrence] = []

    def _qualified(self, name: str) -> str:
        parts = []
        for kind, part in self.stack:
            if parts:
                parts.append(".<locals>." if kind == "function" else ".")
            parts.append(part)
        if parts:
            parts.append(".<locals>." if self.stack[-1][0] == "function" else ".")
        parts.append(name)
        return "".join(parts)

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        body = _body_without_docstring(node)
        is_async = isinstance(node, ast.AsyncFunctionDef)
        normalized = ast.dump(ast.Module(body=body, type_ignores=[]), include_attributes=False)
        fingerprint = hashlib.sha256(f"async={is_async}\n{normalized}".encode("utf-8")).hexdigest()[:12]
        end_line = node.end_lineno or node.lineno
        removed_body = node.body[:len(node.body) - len(body)]
        docstring_lines = sum((stmt.end_lineno or stmt.lineno) - stmt.lineno + 1 for stmt in removed_body)
        lines = end_line - node.lineno + 1 - docstring_lines
        self.entries.append(FunctionOccurrence(
            path=self.path,
            name=node.name,
            qualified_name=self._qualified(node.name),
            kind="method" if self.stack and self.stack[-1][0] == "class" else "function",
            signature=_function_signature(node),
            line=node.lineno,
            end_line=end_line,
            lines=lines,
            is_async=is_async,
            fingerprint=fingerprint,
        ))
        self.stack.append(("function", node.name))
        for statement in node.body:
            self.visit(statement)
        self.stack.pop()

    def visit_FunctionDef(self, node) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node) -> None:
        self._function(node)

    def visit_ClassDef(self, node) -> None:
        self.stack.append(("class", node.name))
        for statement in node.body:
            self.visit(statement)
        self.stack.pop()

    def visit_Lambda(self, node) -> None:
        pass


def build_duplicate_report(project: ProjectContext) -> DuplicateReport:
    py_files = [file for file in project.files if file.language == "python"]
    report = DuplicateReport(python_files=len(py_files))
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
        collector = _FunctionCollector(path)
        collector.visit(tree)
        report.functions.extend(collector.entries)
    report.functions.sort(key=lambda entry: (entry.path, entry.line, entry.qualified_name))
    return report


def _occurrence_payload(entry: FunctionOccurrence) -> dict:
    return {
        "path": entry.path,
        "name": entry.name,
        "qualified_name": entry.qualified_name,
        "kind": entry.kind,
        "signature": entry.signature,
        "line": entry.line,
        "end_line": entry.end_line,
        "is_async": entry.is_async,
    }


def _duplicate_groups(functions: list[FunctionOccurrence], min_lines: int) -> list[dict]:
    by_fingerprint: dict[str, list[FunctionOccurrence]] = {}
    for entry in functions:
        if entry.lines >= min_lines:
            by_fingerprint.setdefault(entry.fingerprint, []).append(entry)

    groups = []
    for fingerprint, entries in by_fingerprint.items():
        if len({entry.path for entry in entries}) < 2:
            continue
        entries.sort(key=lambda entry: (entry.path, entry.line, entry.qualified_name))
        groups.append({
            "fingerprint": fingerprint,
            "lines": min(entry.lines for entry in entries),
            "is_async": entries[0].is_async,
            "occurrences": [_occurrence_payload(entry) for entry in entries],
        })
    groups.sort(key=lambda group: (
        -group["lines"],
        -len(group["occurrences"]),
        group["is_async"],
        group["occurrences"][0]["path"],
        group["fingerprint"],
    ))
    return groups


def serialize_duplicates(
    report: DuplicateReport,
    root: str,
    *,
    min_lines: int = 4,
    limit: int | None = None,
) -> dict:
    matched = _duplicate_groups(report.functions, min_lines)
    selected = matched[:limit] if limit is not None else matched
    counts = {
        "python_files": report.python_files,
        "functions": len(report.functions),
        "duplicate_groups": len(matched),
        "duplicated_functions": sum(len(group["occurrences"]) for group in matched),
        "parse_errors": len(report.parse_errors),
    }
    if min_lines != 4 or limit is not None:
        counts.update(matched=len(matched), reported=len(selected))
    payload = {
        "root": root,
        "counts": counts,
        "groups": selected,
        "parse_errors": report.parse_errors,
        "notes": (
            "Exact AST bodies are compared without their docstrings or declaration names. "
            "Only groups spanning at least two files are reported. Formatting and semantic differences "
            "can hide duplicates, so review each match before refactoring."
        ),
    }
    if limit is not None:
        payload["truncated"] = len(selected) < len(matched)
    return payload
