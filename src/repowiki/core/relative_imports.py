"""Resolve explicit relative Python imports against local module targets."""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from importlib.machinery import BYTECODE_SUFFIXES, EXTENSION_SUFFIXES, SOURCE_SUFFIXES
from pathlib import Path, PurePosixPath

from repowiki.core.models import FileInfo, ProjectContext

_MODULE_SUFFIXES = (
    *SOURCE_SUFFIXES, ".pyi", *BYTECODE_SUFFIXES, *EXTENSION_SUFFIXES,
    ".so", ".pyd", ".dll", ".dylib",
)


def _relative_target(source: str, module: str) -> tuple[str, bool]:
    level = len(module) - len(module.lstrip("."))
    name = module[level:]
    source_parts = PurePosixPath(source).parent.parts
    parents = level - 1
    outside = parents > len(source_parts)
    kept = list(source_parts[:max(0, len(source_parts) - parents)])
    parts = [*kept, *(name.split(".") if name else [])]
    if outside:
        parts = [".."] * (parents - len(source_parts)) + parts
    target = PurePosixPath(*parts).as_posix() if parts else "."
    return target, outside


def _target_exists(root: Path, target: str) -> bool:
    candidate = root.joinpath(*PurePosixPath(target).parts)
    files = [Path(str(candidate) + suffix) for suffix in _MODULE_SUFFIXES]
    files.extend(candidate / f"__init__{suffix}" for suffix in _MODULE_SUFFIXES)
    return any(path.is_file() for path in files) or candidate.is_dir()


def find_unresolved_relative_imports(
    root: str | Path, files: list[FileInfo],
) -> tuple[int, list[dict], list[dict]]:
    """Return checked target count, unresolved targets, and Python parse errors.

    A from-import checks its module, not names that the module may dynamically
    re-export. For ``from . import name``, the explicit submodule is the target.
    Existing directories count as possible namespace packages. No target files
    are opened or executed.
    """
    root = Path(root).resolve()
    checked = 0
    unresolved = []
    errors = []
    for file in sorted(files, key=lambda item: item.path):
        if file.language != "python":
            continue
        path = file.path.replace(os.sep, "/")
        content = file.content or file.preview
        if not content:
            continue
        try:
            tree = ast.parse(content, filename=path)
        except (SyntaxError, ValueError) as exc:
            errors.append({
                "path": path, "line": getattr(exc, "lineno", None) or 1,
                "error": "invalid Python syntax",
            })
            continue

        imports = sorted(
            (node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level),
            key=lambda node: (node.lineno, node.col_offset),
        )
        for node in imports:
            if node.module is not None:
                modules = ["." * node.level + node.module]
            else:
                modules = ["." * node.level + alias.name for alias in node.names if alias.name != "*"]
            for module in modules:
                checked += 1
                target, outside = _relative_target(path, module)
                if outside:
                    reason = "outside_repository"
                elif _target_exists(root, target):
                    continue
                else:
                    reason = "not_found"
                unresolved.append({
                    "path": path, "line": node.lineno, "module": module,
                    "target": target, "reason": reason,
                })

    unresolved.sort(key=lambda item: (item["path"], item["line"], item["module"]))
    errors.sort(key=lambda item: (item["path"], item["line"]))
    return checked, unresolved, errors


@dataclass
class RelativeImportReport:
    """Checked targets, unresolved targets and incomplete-analysis reasons."""

    checked: int = 0
    unresolved: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    partial: list[str] = field(default_factory=list)

    @property
    def partial_coverage(self) -> str:
        return "; ".join(self.partial)


def build_relative_import_report(project: ProjectContext) -> RelativeImportReport:
    """Run the relative import check over an already scanned project."""
    checked, unresolved, errors = find_unresolved_relative_imports(project.root, project.files)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if errors:
        partial.append(f"{len(errors)} Python file(s) could not be parsed")
    return RelativeImportReport(checked=checked, unresolved=unresolved, errors=errors, partial=partial)


def serialize_relative_imports(report: RelativeImportReport, root: str) -> dict:
    """JSON-ready report shared by the CLI and the web API."""
    payload = {"root": root, "checked": report.checked, "unresolved": report.unresolved}
    if report.errors:
        payload["errors"] = report.errors
    if report.partial:
        payload["partial_coverage"] = report.partial_coverage
    return payload
