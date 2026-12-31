"""Static audit of unsafe Python calls.

Zero LLM calls: parse scanned Python files with ``ast`` and flag direct calls
to process-executing builtins, shell execution, and unsafe deserialization
helpers. Imported module and function aliases are resolved for the common
forms; local shadowing is not modelled.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext

_SUBPROCESS_SHELL_FUNCTIONS = frozenset({
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
})

_DIRECT_CALLS: dict[str, tuple[str, str]] = {
    "eval": ("eval", "builtins.eval"),
    "builtins.eval": ("eval", "builtins.eval"),
    "exec": ("exec", "builtins.exec"),
    "builtins.exec": ("exec", "builtins.exec"),
    "os.system": ("shell", "os.system"),
    "os.popen": ("shell", "os.popen"),
    "pickle.load": ("deserialization", "pickle.load"),
    "pickle.loads": ("deserialization", "pickle.loads"),
    "marshal.load": ("deserialization", "marshal.load"),
    "marshal.loads": ("deserialization", "marshal.loads"),
}


@dataclass(frozen=True)
class UnsafeCallFinding:
    path: str
    line: int
    column: int
    kind: str
    function: str


@dataclass
class UnsafeCallReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[UnsafeCallFinding] = field(default_factory=list)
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


def _is_truthy_literal(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and bool(node.value)


def _has_shell_true(call: ast.Call) -> bool:
    return any(
        keyword.arg == "shell" and _is_truthy_literal(keyword.value)
        for keyword in call.keywords
    )


def _unsafe_calls(tree: ast.AST) -> list[tuple[int, int, str, str]]:
    module_aliases, symbol_aliases = _import_aliases(tree)
    calls: list[tuple[int, int, str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        resolved = _resolved_name(node.func, module_aliases, symbol_aliases)
        if resolved is None:
            continue
        direct = _DIRECT_CALLS.get(resolved)
        if direct is not None:
            kind, function = direct
            calls.append((node.lineno, node.col_offset + 1, kind, function))
        elif resolved in _SUBPROCESS_SHELL_FUNCTIONS and _has_shell_true(node):
            calls.append((node.lineno, node.col_offset + 1, "shell", resolved))
    return calls


def build_unsafe_call_report(project: ProjectContext) -> UnsafeCallReport:
    """Find unsafe Python calls across the scanned files."""
    py_files = [file for file in project.files if file.language == "python"]
    report = UnsafeCallReport(python_files=len(py_files))
    for file in sorted(py_files, key=lambda item: item.path):
        content = file.content or file.preview or ""
        path = file.path.replace(os.sep, "/")
        if not content:
            continue
        try:
            tree = ast.parse(content, filename=path)
        except (SyntaxError, ValueError, MemoryError) as exc:
            report.parse_errors.append({
                "path": path,
                "line": _python_error_line(exc) if isinstance(exc, SyntaxError) else 1,
                "error": "invalid Python syntax",
            })
            continue
        report.files_analyzed += 1
        for line, column, kind, function in _unsafe_calls(tree):
            report.findings.append(
                UnsafeCallFinding(path=path, line=line, column=column, kind=kind, function=function)
            )
    report.findings.sort(key=lambda entry: (entry.path, entry.line, entry.column, entry.kind, entry.function))
    return report


def serialize_unsafe_calls(report: UnsafeCallReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    kind_counts = {"eval": 0, "exec": 0, "shell": 0, "deserialization": 0}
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
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Flags direct eval/exec calls, os.system/os.popen, subprocess run/Popen/call/"
            "check_call/check_output with a literal truthy shell keyword, and pickle/marshal "
            "load/loads calls. Common import aliases are resolved; local shadowing, indirect "
            "references, and computed shell arguments are not modelled. Findings are a review "
            "shortlist, not a runtime proof."
        ),
    }
