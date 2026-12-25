"""Static environment-variable reads in Python and JavaScript/TypeScript files.

Python reads are found from the AST for ``os.getenv``, ``os.environ.get``,
``os.environ.pop``, ``os.environ.setdefault``, ``os.environ[...]`` and the
matching ``from os import ...`` aliases. JavaScript/TypeScript reads use the
literal ``process.env`` and ``import.meta.env`` forms. Dynamic names,
computed access and framework-specific configuration loaders are outside this
shortlist, and string/comment examples in JS/TS files can still match.
"""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class EnvVarUsage:
    name: str
    path: str
    line: int
    language: str
    source: str


@dataclass
class EnvVarReport:
    python_files: int = 0
    js_files: int = 0
    usages: list[EnvVarUsage] = field(default_factory=list)
    dynamic_reads: int = 0
    parse_errors: list[dict] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return bool(self.parse_errors)


_JS_READ_RE = re.compile(
    r"(?:\bprocess\.env|\bimport\.meta\.env)"
    r"(?:\.([A-Za-z_][A-Za-z0-9_]*)"
    r"|\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\])"
)
_JS_LANGUAGES = {"javascript", "typescript", "jsx", "tsx"}


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _literal_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        name = node.value.strip()
        return name or None
    return None


def _python_usages(tree: ast.Module, path: str, content: str) -> tuple[list[EnvVarUsage], int]:
    os_names: set[str] = set()
    getenv_names: set[str] = set()
    environ_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "os":
                    os_names.add(alias.asname or "os")
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                if alias.name == "getenv":
                    getenv_names.add(alias.asname or "getenv")
                elif alias.name == "environ":
                    environ_names.add(alias.asname or "environ")

    def is_environ(node: ast.AST) -> bool:
        if isinstance(node, ast.Name) and node.id in environ_names:
            return True
        return (
            isinstance(node, ast.Attribute)
            and node.attr == "environ"
            and isinstance(node.value, ast.Name)
            and node.value.id in os_names
        )

    def source_of(node: ast.AST) -> str:
        segment = ast.get_source_segment(content, node)
        if segment:
            return " ".join(segment.split())
        return ast.unparse(node)

    usages: list[EnvVarUsage] = []
    dynamic = 0
    for node in ast.walk(tree):
        name_node: ast.AST | None = None
        matched = False
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in getenv_names:
                matched = True
                name_node = node.args[0] if node.args else None
            elif isinstance(func, ast.Attribute):
                if (
                    func.attr == "getenv"
                    and isinstance(func.value, ast.Name)
                    and func.value.id in os_names
                ):
                    matched = True
                    name_node = node.args[0] if node.args else None
                elif func.attr in {"get", "pop", "setdefault"} and is_environ(func.value):
                    matched = True
                    name_node = node.args[0] if node.args else None
        elif isinstance(node, ast.Subscript) and is_environ(node.value):
            matched = True
            name_node = node.slice
        if not matched:
            continue
        name = _literal_name(name_node) if name_node is not None else None
        if name is None:
            dynamic += 1
            continue
        usages.append(EnvVarUsage(name, path, getattr(node, "lineno", 0), "python", source_of(node)))
    usages.sort(key=lambda item: (item.line, item.name))
    return usages, dynamic


def _js_usages(path: str, content: str, language: str) -> list[EnvVarUsage]:
    usages = []
    for match in _JS_READ_RE.finditer(content):
        name = match.group(1) or match.group(2)
        line = content.count("\n", 0, match.start()) + 1
        line_start = content.rfind("\n", 0, match.start()) + 1
        line_end = content.find("\n", match.start())
        if line_end < 0:
            line_end = len(content)
        source = content[line_start:line_end].strip()
        usages.append(EnvVarUsage(name, path, line, language, " ".join(source.split())))
    return usages


def build_env_vars_report(project: ProjectContext) -> EnvVarReport:
    """Collect literal environment-variable reads from scanned files."""
    report = EnvVarReport()
    for file in sorted(project.files, key=lambda item: item.path):
        path = _posix(file.path)
        content = file.content or file.preview or ""
        if file.language == "python":
            report.python_files += 1
            try:
                tree = ast.parse(content)
            except (SyntaxError, ValueError, MemoryError) as exc:
                message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
                report.parse_errors.append({"path": path, "error": message})
                continue
            usages, dynamic = _python_usages(tree, path, content)
            report.usages.extend(usages)
            report.dynamic_reads += dynamic
        elif file.language in _JS_LANGUAGES:
            report.js_files += 1
            report.usages.extend(_js_usages(path, content, file.language))
    report.usages.sort(key=lambda item: (item.name, item.path, item.line))
    return report


def filter_declared(report: EnvVarReport, declared: set[str]) -> list[str]:
    """Return variable names read in code that are absent from a declared set."""
    return sorted({usage.name for usage in report.usages if usage.name not in declared})


def serialize_env_vars(
    report: EnvVarReport, root: str, *, declared: set[str] | None = None
) -> dict:
    """JSON-ready report shared by the CLI and the web API."""
    grouped: dict[str, list[EnvVarUsage]] = {}
    for usage in report.usages:
        grouped.setdefault(usage.name, []).append(usage)
    variables = []
    for name in sorted(grouped):
        usages = grouped[name]
        variables.append(
            {
                "name": name,
                "files": sorted({item.path for item in usages}),
                "usages": [
                    {
                        "path": item.path,
                        "line": item.line,
                        "language": item.language,
                        "source": item.source,
                    }
                    for item in usages
                ],
            }
        )
    payload = {
        "root": root,
        "variables": variables,
        "counts": {
            "python_files": report.python_files,
            "js_files": report.js_files,
            "variables": len(variables),
            "usages": len(report.usages),
            "dynamic_reads": report.dynamic_reads,
            "parse_errors": len(report.parse_errors),
        },
        "parse_errors": report.parse_errors,
    }
    if declared is not None:
        undeclared = filter_declared(report, declared)
        payload["declared"] = sorted(declared)
        payload["undeclared"] = undeclared
        payload["counts"]["declared"] = len(declared)
        payload["counts"]["undeclared"] = len(undeclared)
    return payload


def read_declared_file(path: str) -> set[str]:
    """Read variable names from a dotenv-style file or one-name-per-line list."""
    names: set[str] = set()
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            key = line.split("=", 1)[0].strip()
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                names.add(key)
    return names
