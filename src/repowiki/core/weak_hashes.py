"""Static audit of weak Python hash constructors.

Zero LLM calls: parse scanned Python files with ``ast`` and flag direct
``hashlib.md5`` / ``hashlib.sha1`` calls and ``hashlib.new`` with a literal
weak algorithm name. Imported aliases are resolved; calls explicitly marked
``usedforsecurity=False`` are skipped because they declare a non-security use.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext

_WEAK_ALGORITHMS = frozenset({"md5", "sha1"})


@dataclass(frozen=True)
class WeakHashFinding:
    path: str
    line: int
    column: int
    algorithm: str
    function: str


@dataclass
class WeakHashReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[WeakHashFinding] = field(default_factory=list)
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


def _literal_string(node: ast.expr | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value.lower()
    return None


def _suppresses_security_use(call: ast.Call) -> bool:
    return any(
        keyword.arg == "usedforsecurity"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is False
        for keyword in call.keywords
    )


def _weak_hash_calls(tree: ast.AST) -> list[tuple[int, int, str, str]]:
    module_aliases, symbol_aliases = _import_aliases(tree)
    calls: list[tuple[int, int, str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _suppresses_security_use(node):
            continue
        resolved = _resolved_name(node.func, module_aliases, symbol_aliases)
        if resolved is None:
            continue
        if resolved in {"hashlib.md5", "hashlib.sha1"}:
            algorithm = resolved.rsplit(".", 1)[1]
            calls.append((node.lineno, node.col_offset + 1, algorithm, resolved))
        elif resolved == "hashlib.new":
            name_node = node.args[0] if node.args else None
            if name_node is None:
                for keyword in node.keywords:
                    if keyword.arg == "name":
                        name_node = keyword.value
                        break
            algorithm = _literal_string(name_node)
            if algorithm in _WEAK_ALGORITHMS:
                calls.append((node.lineno, node.col_offset + 1, algorithm, "hashlib.new"))
    return calls


def build_weak_hash_report(project: ProjectContext) -> WeakHashReport:
    """Find weak Python hash calls across the scanned files."""
    py_files = [file for file in project.files if file.language == "python"]
    report = WeakHashReport(python_files=len(py_files))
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
        for line, column, algorithm, function in _weak_hash_calls(tree):
            report.findings.append(
                WeakHashFinding(
                    path=path, line=line, column=column, algorithm=algorithm, function=function
                )
            )
    report.findings.sort(
        key=lambda entry: (
            entry.path, entry.line, entry.column, entry.algorithm, entry.function
        )
    )
    return report


def serialize_weak_hashes(report: WeakHashReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    algorithm_counts = {"md5": 0, "sha1": 0}
    for finding in report.findings:
        algorithm_counts[finding.algorithm] = algorithm_counts.get(finding.algorithm, 0) + 1
    return {
        "root": root,
        "counts": {
            "python_files": report.python_files,
            "files_analyzed": report.files_analyzed,
            "findings": len(report.findings),
            "algorithms": algorithm_counts,
            "parse_errors": len(report.parse_errors),
        },
        "findings": [
            {
                "path": entry.path,
                "line": entry.line,
                "column": entry.column,
                "algorithm": entry.algorithm,
                "function": entry.function,
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Flags direct hashlib.md5/hashlib.sha1 calls and hashlib.new with a literal "
            "md5 or sha1 name. Common import aliases are resolved; calls marked "
            "usedforsecurity=False are skipped. HMAC digest callables, local shadowing "
            "and indirect references are not modelled. Findings are a review shortlist, "
            "not a runtime proof."
        ),
    }
