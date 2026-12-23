"""Cyclomatic complexity for Python functions from the scanned AST."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext
from .symbols import _function_signature


@dataclass
class FunctionComplexity:
    path: str
    name: str
    qualified_name: str
    kind: str
    signature: str
    line: int
    end_line: int
    complexity: int
    is_async: bool


@dataclass
class ComplexityReport:
    python_files: int = 0
    functions: list[FunctionComplexity] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


class _DecisionCounter(ast.NodeVisitor):
    def __init__(self) -> None:
        self.count = 1

    def visit_FunctionDef(self, node) -> None:
        pass

    def visit_AsyncFunctionDef(self, node) -> None:
        pass

    def visit_Lambda(self, node) -> None:
        pass

    def visit_ClassDef(self, node) -> None:
        pass

    def visit_If(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_For(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_While(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node) -> None:
        self.count += len(node.values) - 1
        self.generic_visit(node)

    def visit_IfExp(self, node) -> None:
        self.count += 1
        self.generic_visit(node)

    def visit_comprehension(self, node) -> None:
        self.count += len(node.ifs)
        self.generic_visit(node)

    def visit_match_case(self, node) -> None:
        if (
            node.guard is not None
            or not isinstance(node.pattern, ast.MatchAs)
            or node.pattern.pattern is not None
        ):
            self.count += 1
        self.generic_visit(node)


def _complexity(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    counter = _DecisionCounter()
    for statement in node.body:
        counter.visit(statement)
    return counter.count


class _FunctionCollector(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.stack: list[tuple[str, str]] = []
        self.entries: list[FunctionComplexity] = []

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
        qualified = self._qualified(node.name)
        kind = "method" if self.stack and self.stack[-1][0] == "class" else "function"
        self.entries.append(
            FunctionComplexity(
                path=self.path,
                name=node.name,
                qualified_name=qualified,
                kind=kind,
                signature=_function_signature(node),
                line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                complexity=_complexity(node),
                is_async=isinstance(node, ast.AsyncFunctionDef),
            )
        )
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


def build_complexity_report(project: ProjectContext) -> ComplexityReport:
    py_files = [file for file in project.files if file.language == "python"]
    report = ComplexityReport(python_files=len(py_files))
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
    report.functions.sort(key=lambda entry: (-entry.complexity, entry.path, entry.qualified_name))
    return report


def serialize_complexity(
    report: ComplexityReport,
    root: str,
    *,
    min_complexity: int = 1,
    limit: int | None = None,
) -> dict:
    matched = [entry for entry in report.functions if entry.complexity >= min_complexity]
    selected = matched[:limit] if limit is not None else matched
    entries = [
        {
            "path": entry.path,
            "name": entry.name,
            "qualified_name": entry.qualified_name,
            "kind": entry.kind,
            "signature": entry.signature,
            "line": entry.line,
            "end_line": entry.end_line,
            "complexity": entry.complexity,
            "is_async": entry.is_async,
        }
        for entry in selected
    ]
    counts = {
        "python_files": report.python_files,
        "functions": len(report.functions),
        "max_complexity": max((entry.complexity for entry in report.functions), default=0),
        "parse_errors": len(report.parse_errors),
    }
    if min_complexity != 1 or limit is not None:
        counts.update(matched=len(matched), reported=len(entries))
    payload = {
        "root": root,
        "counts": counts,
        "functions": entries,
        "parse_errors": report.parse_errors,
        "notes": (
            "Cyclomatic complexity counts decision points per function, starting at one. "
            "Nested functions are reported separately and never counted in their parent. "
            "It is a review guide, not a maintainability score or a claim about runtime paths."
        ),
    }
    if limit is not None:
        payload["truncated"] = len(entries) < len(matched)
    return payload
