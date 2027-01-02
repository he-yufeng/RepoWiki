"""Static audit of synchronous blocking calls inside Python async functions.

Zero LLM calls: parse scanned Python files with ``ast`` and flag known blocking
calls in the executable body of ``async def`` functions. The traversal is
scope-aware: nested regular functions, classes and lambdas are not attributed
to the enclosing coroutine, and common import aliases are resolved. Findings
are a review shortlist, not a runtime proof.
"""

from __future__ import annotations

import ast
import os
import warnings
from dataclasses import dataclass, field

from .models import ProjectContext

_KINDS = ("sleep", "sync-http", "blocking-subprocess", "blocking-io")

_CALLEES: dict[str, tuple[str, str]] = {
    "time.sleep": ("sleep", "time.sleep"),
    "input": ("blocking-io", "input"),
    "builtins.input": ("blocking-io", "input"),
    "requests.request": ("sync-http", "requests.request"),
    "requests.get": ("sync-http", "requests.get"),
    "requests.post": ("sync-http", "requests.post"),
    "requests.put": ("sync-http", "requests.put"),
    "requests.patch": ("sync-http", "requests.patch"),
    "requests.delete": ("sync-http", "requests.delete"),
    "requests.head": ("sync-http", "requests.head"),
    "requests.options": ("sync-http", "requests.options"),
    "httpx.request": ("sync-http", "httpx.request"),
    "httpx.get": ("sync-http", "httpx.get"),
    "httpx.post": ("sync-http", "httpx.post"),
    "httpx.put": ("sync-http", "httpx.put"),
    "httpx.patch": ("sync-http", "httpx.patch"),
    "httpx.delete": ("sync-http", "httpx.delete"),
    "httpx.head": ("sync-http", "httpx.head"),
    "httpx.options": ("sync-http", "httpx.options"),
    "httpx.stream": ("sync-http", "httpx.stream"),
    "urllib.request.urlopen": ("sync-http", "urllib.request.urlopen"),
    "subprocess.run": ("blocking-subprocess", "subprocess.run"),
    "subprocess.call": ("blocking-subprocess", "subprocess.call"),
    "subprocess.check_call": ("blocking-subprocess", "subprocess.check_call"),
    "subprocess.check_output": ("blocking-subprocess", "subprocess.check_output"),
    "os.system": ("blocking-subprocess", "os.system"),
    "os.popen": ("blocking-subprocess", "os.popen"),
}


@dataclass(frozen=True)
class BlockingCallFinding:
    path: str
    line: int
    column: int
    kind: str
    function: str
    callee: str


@dataclass
class BlockingCallReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[BlockingCallFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _python_error_line(error: SyntaxError) -> int:
    return error.lineno if isinstance(error.lineno, int) and error.lineno > 0 else 1


def _import_aliases(tree: ast.AST) -> tuple[dict[str, str], dict[str, str]]:
    module_aliases: dict[str, str] = {}
    symbol_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    module_aliases[alias.asname] = alias.name
                else:
                    root = alias.name.split(".", 1)[0]
                    module_aliases[root] = root
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                if alias.name != "*":
                    symbol_aliases[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return module_aliases, symbol_aliases


def _dotted_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else None
    return None


def _resolved_name(
    func: ast.expr, module_aliases: dict[str, str], symbol_aliases: dict[str, str]
) -> str | None:
    if isinstance(func, ast.Name):
        return symbol_aliases.get(func.id, func.id)
    dotted = _dotted_name(func)
    if not dotted:
        return None
    root, sep, rest = dotted.partition(".")
    if root in module_aliases:
        return module_aliases[root] + (f".{rest}" if sep else "")
    return dotted


def _popen_wait_callee(
    call: ast.Call, module_aliases: dict[str, str], symbol_aliases: dict[str, str]
) -> str | None:
    func = call.func
    if not isinstance(func, ast.Attribute) or func.attr not in {"wait", "communicate"}:
        return None
    if not isinstance(func.value, ast.Call):
        return None
    resolved = _resolved_name(func.value.func, module_aliases, symbol_aliases)
    if resolved == "subprocess.Popen":
        return f"subprocess.Popen.{func.attr}"
    return None


def _scope_parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _qualname(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    parts: list[str] = []
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        parts.append(node.name)
    current = node
    while current in parents:
        parent = parents[current]
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            parts.append(parent.name)
        current = parent
    return ".".join(reversed(parts))


def _calls_in_async_body(node: ast.AsyncFunctionDef) -> list[ast.Call]:
    calls: list[ast.Call] = []
    stack = list(reversed(node.body))
    while stack:
        current = stack.pop()
        if isinstance(current, ast.Call):
            calls.append(current)
        if isinstance(
            current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(current))))
    return calls


def _blocking_calls(tree: ast.AST) -> list[tuple[int, int, str, str, str]]:
    module_aliases, symbol_aliases = _import_aliases(tree)
    parents = _scope_parents(tree)
    findings: list[tuple[int, int, str, str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        function = _qualname(node, parents)
        for call in _calls_in_async_body(node):
            resolved = _resolved_name(call.func, module_aliases, symbol_aliases)
            direct = _CALLEES.get(resolved) if resolved else None
            if direct is not None:
                kind, callee = direct
                findings.append((call.lineno, call.col_offset + 1, kind, function, callee))
                continue
            popen_callee = _popen_wait_callee(call, module_aliases, symbol_aliases)
            if popen_callee is not None:
                findings.append(
                    (call.lineno, call.col_offset + 1, "blocking-subprocess", function, popen_callee)
                )
    return findings


def build_blocking_call_report(project: ProjectContext) -> BlockingCallReport:
    """Find synchronous blocking calls inside Python async functions."""
    py_files = [file for file in project.files if file.language == "python"]
    report = BlockingCallReport(python_files=len(py_files))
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
        for line, column, kind, function, callee in _blocking_calls(tree):
            report.findings.append(
                BlockingCallFinding(
                    path=path,
                    line=line,
                    column=column,
                    kind=kind,
                    function=function,
                    callee=callee,
                )
            )
    report.findings.sort(
        key=lambda entry: (
            entry.path,
            entry.line,
            entry.column,
            entry.kind,
            entry.function,
            entry.callee,
        )
    )
    return report


def serialize_blocking_calls(report: BlockingCallReport, root: str) -> dict:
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
                "kind": entry.kind,
                "function": entry.function,
                "callee": entry.callee,
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Flags time.sleep, synchronous requests/httpx/urllib calls, blocking "
            "subprocess helpers and os.system/os.popen, input(), and direct "
            "Popen(...).wait()/communicate() chains inside async def bodies. "
            "Nested regular functions, classes, lambdas, decorators, annotations "
            "and defaults are not attributed to the enclosing coroutine. Common "
            "import aliases are resolved; local shadowing, helper wrappers and "
            "variable-mediated waits are not modelled. Findings are a review "
            "shortlist, not a runtime proof."
        ),
    }
