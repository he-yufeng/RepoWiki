"""Static audit of mutable default arguments in Python functions.

Zero LLM calls: parse scanned Python files with the standard AST and flag
mutable literals, comprehensions, built-in collection constructors and
imported collections constructors used as default values. No files are
executed or imported.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field

from .models import ProjectContext

_BUILTIN_CONSTRUCTORS = frozenset({"list", "dict", "set", "bytearray"})
_COLLECTION_CONSTRUCTORS = {
    "Counter": "counter",
    "OrderedDict": "ordereddict",
    "defaultdict": "defaultdict",
    "deque": "deque",
}
_KINDS = ("list", "dict", "set", "bytearray", "deque", "defaultdict", "ordereddict", "counter")


@dataclass(frozen=True)
class MutableDefaultFinding:
    path: str
    line: int
    column: int
    function: str
    argument: str
    kind: str


@dataclass
class MutableDefaultReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[MutableDefaultFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _python_error_line(error: SyntaxError) -> int:
    return error.lineno if isinstance(error.lineno, int) and error.lineno > 0 else 1


def _mutable_default_kind(
    node: ast.AST,
    module_aliases: dict[str, str],
    direct_aliases: dict[str, str],
) -> str | None:
    if isinstance(node, (ast.List, ast.ListComp)):
        return "list"
    if isinstance(node, (ast.Dict, ast.DictComp)):
        return "dict"
    if isinstance(node, (ast.Set, ast.SetComp)):
        return "set"
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Name):
        if func.id in _BUILTIN_CONSTRUCTORS:
            return func.id
        return direct_aliases.get(func.id)
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and module_aliases.get(func.value.id) == "collections"
    ):
        return _COLLECTION_CONSTRUCTORS.get(func.attr)
    return None


def _function_defaults(args: ast.arguments) -> list[tuple[ast.arg, ast.expr]]:
    positional = [*args.posonlyargs, *args.args]
    offset = len(positional) - len(args.defaults)
    defaults = list(zip(positional[offset:], args.defaults))
    defaults.extend(
        (arg, default) for arg, default in zip(args.kwonlyargs, args.kw_defaults) if default is not None
    )
    return defaults


def _python_mutable_defaults(tree: ast.AST) -> list[tuple[int, int, str, str, str]]:
    module_aliases: dict[str, str] = {}
    direct_aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "collections":
                    module_aliases[alias.asname or alias.name] = "collections"
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "collections":
            for alias in node.names:
                kind = _COLLECTION_CONSTRUCTORS.get(alias.name)
                if kind is not None:
                    direct_aliases[alias.asname or alias.name] = kind

    findings: list[tuple[int, int, str, str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for arg, default in _function_defaults(node.args):
            kind = _mutable_default_kind(default, module_aliases, direct_aliases)
            if kind is None:
                continue
            findings.append((default.lineno, default.col_offset + 1, node.name, arg.arg, kind))
    return findings


def build_mutable_defaults_report(project: ProjectContext) -> MutableDefaultReport:
    """Find mutable default arguments in scanned Python files."""
    report = MutableDefaultReport()
    for file in sorted(project.files, key=lambda item: item.path):
        if file.language != "python":
            continue
        report.python_files += 1
        content = file.content or file.preview or ""
        path = file.path.replace(os.sep, "/")
        if not content:
            continue
        try:
            tree = ast.parse(content)
        except (SyntaxError, ValueError, MemoryError) as exc:
            line = _python_error_line(exc) if isinstance(exc, SyntaxError) else 1
            report.parse_errors.append({"path": path, "line": line, "error": "invalid Python syntax"})
            continue
        report.files_analyzed += 1
        for line, column, function, argument, kind in _python_mutable_defaults(tree):
            report.findings.append(
                MutableDefaultFinding(
                    path=path,
                    line=line,
                    column=column,
                    function=function,
                    argument=argument,
                    kind=kind,
                )
            )
    report.findings.sort(
        key=lambda entry: (entry.path, entry.line, entry.column, entry.function, entry.argument, entry.kind)
    )
    return report


def serialize_mutable_defaults(report: MutableDefaultReport, root: str) -> dict:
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
                "function": entry.function,
                "argument": entry.argument,
                "kind": entry.kind,
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "Python findings cover mutable list, dict and set literals and comprehensions, "
            "calls to list/dict/set/bytearray, and calls to directly or module-imported "
            "collections.deque, defaultdict, OrderedDict and Counter used as parameter "
            "defaults. A finding does not prove the function mutates the default; class "
            "attributes and factory-based defaults are out of scope. Findings are a static "
            "shortlist, not a runtime proof."
        ),
    }
