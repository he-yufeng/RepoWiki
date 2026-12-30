"""Static audit of leftover debugger entry points.

Zero LLM calls: parse Python calls to breakpoint() and common pdb-style
entry points, and scan JavaScript/TypeScript for line-leading debugger
statements. No files are executed or imported.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field

from .models import ProjectContext

_DEBUGGER_MODULES = frozenset({"pdb", "ipdb", "pudb", "web_pdb", "rpdb", "pdbpp"})
_DEBUGGER_ATTRS = frozenset({"set_trace", "post_mortem"})
_SCRIPT_LANGUAGES = frozenset({"javascript", "typescript", "jsx", "tsx"})
_JS_DEBUGGER_RE = re.compile(r"^\s*(debugger)\s*;?\s*(?://.*)?$")


@dataclass(frozen=True)
class DebuggerFinding:
    path: str
    line: int
    column: int
    kind: str


@dataclass
class DebuggerReport:
    python_files: int = 0
    script_files: int = 0
    files_analyzed: int = 0
    findings: list[DebuggerFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _python_error_line(error: SyntaxError) -> int:
    return error.lineno if isinstance(error.lineno, int) and error.lineno > 0 else 1


def _python_debugger_calls(tree: ast.AST) -> list[tuple[int, int, str]]:
    module_aliases: dict[str, str] = {}
    direct_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in _DEBUGGER_MODULES:
                    module_aliases[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in _DEBUGGER_MODULES:
            for alias in node.names:
                if alias.name in _DEBUGGER_ATTRS:
                    direct_aliases[alias.asname or alias.name] = alias.name

    calls: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Name):
            if func.id == "breakpoint":
                calls.append((node.lineno, node.col_offset + 1, "breakpoint"))
            elif func.id in direct_aliases:
                calls.append((node.lineno, node.col_offset + 1, direct_aliases[func.id]))
        elif (
            isinstance(func, ast.Attribute)
            and func.attr in _DEBUGGER_ATTRS
            and isinstance(func.value, ast.Name)
            and func.value.id in module_aliases
        ):
            calls.append((node.lineno, node.col_offset + 1, func.attr))
    return calls


def _scan_script(content: str, path: str) -> list[DebuggerFinding]:
    findings: list[DebuggerFinding] = []
    in_block_comment = False
    for line_no, line in enumerate(content.splitlines(), 1):
        stripped = line.lstrip()
        if in_block_comment:
            if "*/" in stripped:
                in_block_comment = False
            continue
        if stripped.startswith("/*"):
            if "*/" not in stripped:
                in_block_comment = True
            continue
        if stripped.startswith("//"):
            continue
        match = _JS_DEBUGGER_RE.match(line)
        if match is not None:
            findings.append(
                DebuggerFinding(
                    path=path, line=line_no, column=match.start(1) + 1, kind="debugger"
                )
            )
    return findings


def build_debugger_report(project: ProjectContext) -> DebuggerReport:
    """Find leftover debugger entry points in Python and JS/TS scanned files."""
    report = DebuggerReport()
    for file in sorted(project.files, key=lambda item: item.path):
        content = file.content or file.preview or ""
        path = file.path.replace(os.sep, "/")
        if file.language == "python":
            report.python_files += 1
            if not content:
                continue
            try:
                tree = ast.parse(content)
            except (SyntaxError, ValueError, MemoryError) as exc:
                line = _python_error_line(exc) if isinstance(exc, SyntaxError) else 1
                report.parse_errors.append({
                    "path": path,
                    "line": line,
                    "error": "invalid Python syntax",
                })
                continue
            report.files_analyzed += 1
            for line, column, kind in _python_debugger_calls(tree):
                report.findings.append(DebuggerFinding(path=path, line=line, column=column, kind=kind))
        elif file.language in _SCRIPT_LANGUAGES:
            report.script_files += 1
            if not content:
                continue
            report.files_analyzed += 1
            report.findings.extend(_scan_script(content, path))
    report.findings.sort(key=lambda entry: (entry.path, entry.line, entry.column, entry.kind))
    return report


def serialize_debuggers(report: DebuggerReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    kind_counts = {"breakpoint": 0, "set_trace": 0, "post_mortem": 0, "debugger": 0}
    for finding in report.findings:
        kind_counts[finding.kind] = kind_counts.get(finding.kind, 0) + 1
    return {
        "root": root,
        "counts": {
            "python_files": report.python_files,
            "script_files": report.script_files,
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
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Python findings cover breakpoint() calls and set_trace/post_mortem calls on "
            "imported pdb, ipdb, pudb, web_pdb, rpdb or pdbpp modules and their direct "
            "imports. JavaScript and TypeScript files only match line-leading debugger "
            "statements; strings, inline expressions and multi-line comments are not fully "
            "parsed. Findings are a static shortlist, not a runtime proof."
        ),
    }
