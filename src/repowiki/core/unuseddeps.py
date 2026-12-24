"""Declared Python and JavaScript dependencies that no scanned source imports.

Manifests are read without executing the project: ``pyproject.toml`` (project
dependencies and optional-dependencies), ``requirements*.txt`` and
``package.json``. Python imports come from the AST and JavaScript/TypeScript
imports from static specifier patterns. Runtime dependency groups are checked
by default; dev and optional groups join when ``include_dev`` is true.

Distribution names do not always match their import names, so a small table of
common Python aliases is mapped. Dynamic imports, plugin entry points, type
packages and build-time configuration are outside this static scan, which is a
review shortlist rather than proof that a dependency can be removed.
"""

from __future__ import annotations

import ast
import json
import os
import posixpath
import re
from dataclasses import dataclass, field

from .models import ProjectContext

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10
    tomllib = None  # type: ignore[assignment]


@dataclass(frozen=True)
class DeclaredDependency:
    name: str
    manifest: str
    group: str
    requirement: str


@dataclass
class UnusedDependencyReport:
    manifests: int = 0
    declared: list[DeclaredDependency] = field(default_factory=list)
    considered: int = 0
    unused: list[DeclaredDependency] = field(default_factory=list)
    python_files: int = 0
    js_files: int = 0
    errors: list[dict] = field(default_factory=list)


_REQUIREMENT_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_JS_PATTERNS = (
    re.compile(r"""\bimport\s+[^;'"]*?\bfrom\s*['"]([^'"]+)['"]""", re.DOTALL),
    re.compile(r"""\bexport\s+[^;'"]*?\bfrom\s*['"]([^'"]+)['"]""", re.DOTALL),
    re.compile(r"""\bimport\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
    re.compile(r"""\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
)

# Distribution name -> import root names, normalized to lowercase underscores.
_PYTHON_ALIASES = {
    "python_dotenv": {"dotenv"},
    "pyyaml": {"yaml"},
    "pillow": {"pil"},
    "beautifulsoup4": {"bs4"},
    "scikit_learn": {"sklearn"},
    "opencv_python": {"cv2"},
    "opencv_python_headless": {"cv2"},
    "opencv_contrib_python": {"cv2"},
    "python_dateutil": {"dateutil"},
    "pyjwt": {"jwt"},
    "attrs": {"attr", "attrs"},
}

_RUNTIME_GROUPS = {"project", "requirements", "dependencies", "peerDependencies", "optionalDependencies"}


def _posix(path: str) -> str:
    return path.replace(os.sep, "/")


def _norm_python(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def _python_candidates(name: str) -> set[str]:
    normalized = _norm_python(name)
    return {normalized} | _PYTHON_ALIASES.get(normalized, set())


def _requirement_name(requirement: str) -> str:
    text = requirement.strip()
    if not text or text.startswith(("-", ".", "/", "git+", "http:", "https:", "file:", "~")):
        return ""
    match = _REQUIREMENT_RE.match(text)
    return match.group(1) if match else ""


def _manifest_kind(path: str) -> str:
    base = posixpath.basename(path)
    if base == "pyproject.toml":
        return "pyproject"
    if base == "package.json":
        return "package"
    if base.startswith("requirements") and base.endswith(".txt"):
        return "requirements"
    if "/requirements/" in f"/{path}" and base.endswith(".txt"):
        return "requirements"
    return ""


def _requirements_group(path: str) -> str:
    base = posixpath.basename(path).lower()
    if any(token in base for token in ("dev", "test", "lint", "doc", "ci")):
        return "requirements-dev"
    return "requirements"


def _is_considered(dep: DeclaredDependency, include_dev: bool) -> bool:
    return dep.group in _RUNTIME_GROUPS or include_dev


def _scan_toml_array(text: str) -> list[str] | None:
    """Read a TOML array of strings starting at the first '['.

    Returns None when the closing bracket has not arrived yet, so the caller
    can append another line. Non-string array entries are ignored.
    """
    start = text.find("[")
    if start < 0:
        return None
    values: list[str] = []
    pos = start + 1
    while pos < len(text):
        char = text[pos]
        if char == "#":
            newline = text.find("\n", pos)
            if newline < 0:
                return None
            pos = newline + 1
            continue
        if char.isspace() or char == ",":
            pos += 1
            continue
        if char in ('"', "'"):
            quote = char
            pos += 1
            chars: list[str] = []
            closed = False
            while pos < len(text):
                current = text[pos]
                if quote == '"' and current == "\\" and pos + 1 < len(text):
                    nxt = text[pos + 1]
                    chars.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, nxt))
                    pos += 2
                    continue
                if current == quote:
                    pos += 1
                    closed = True
                    break
                chars.append(current)
                pos += 1
            if not closed:
                return None
            values.append("".join(chars))
            continue
        if char == "]":
            return values
        while pos < len(text) and text[pos] not in ",]":
            pos += 1
        if pos >= len(text):
            return None
        if text[pos] == "]":
            return values
        pos += 1
    return None


def _parse_pyproject_fallback(text: str) -> list[tuple[str, str]]:
    """Minimal dependency reader used on Python 3.10 where tomllib is absent."""
    lines = text.splitlines()
    section = ""
    entries: list[tuple[str, str]] = []
    index = 0
    while index < len(lines):
        raw = lines[index]
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue
        if stripped.startswith("[") and stripped.endswith("]") and "=" not in stripped:
            section = stripped[1:-1].strip()
            index += 1
            continue
        if "=" not in raw:
            index += 1
            continue
        key_raw, value_raw = raw.split("=", 1)
        key = key_raw.strip().strip("\"'")
        wanted = (section == "project" and key == "dependencies") or section == "project.optional-dependencies"
        if not wanted:
            index += 1
            continue
        buffer = value_raw
        end = index
        values: list[str] | None = None
        while values is None:
            values = _scan_toml_array(buffer)
            if values is not None:
                break
            end += 1
            if end >= len(lines):
                raise ValueError(f"unclosed dependency array for {key}")
            buffer += "\n" + lines[end]
        group = "project" if section == "project" else f"optional:{key}"
        entries.extend((group, item) for item in values)
        index = end + 1
    return entries


def _parse_pyproject(text: str) -> list[tuple[str, str]]:
    if tomllib is None:
        return _parse_pyproject_fallback(text)
    try:
        data = tomllib.loads(text)
    except Exception as exc:
        raise ValueError(f"invalid TOML: {exc}") from None
    project = data.get("project")
    if not isinstance(project, dict):
        return []
    entries: list[tuple[str, str]] = []
    dependencies = project.get("dependencies")
    if isinstance(dependencies, list):
        entries.extend(("project", item) for item in dependencies if isinstance(item, str))
    optional = project.get("optional-dependencies")
    if isinstance(optional, dict):
        for group_name in sorted(optional):
            items = optional.get(group_name)
            if isinstance(items, list):
                entries.extend(
                    (f"optional:{group_name}", item)
                    for item in items
                    if isinstance(item, str)
                )
    return entries


def _parse_requirements(text: str) -> list[str]:
    entries: list[str] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if _requirement_name(line):
            entries.append(line)
    return entries


def _parse_package_json(text: str) -> list[tuple[str, str, str]]:
    payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError("package.json must contain a JSON object")
    entries: list[tuple[str, str, str]] = []
    for group in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        block = payload.get(group)
        if not isinstance(block, dict):
            continue
        for name in sorted(block):
            version = block[name]
            if isinstance(name, str) and isinstance(version, str):
                entries.append((group, name, version))
    return entries


def _python_import_roots(content: str) -> set[str]:
    tree = ast.parse(content)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(_norm_python(alias.name.split(".", 1)[0]))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module != "__future__":
                roots.add(_norm_python(node.module.split(".", 1)[0]))
    return roots


def _js_package_root(specifier: str) -> str:
    spec = specifier.strip()
    if not spec or spec.startswith((".", "/", "#", "~", "http:", "https:", "node:", "data:", "virtual:")):
        return ""
    if spec.startswith("@"):
        parts = spec.split("/")
        return "/".join(parts[:2]).lower() if len(parts) >= 2 else ""
    return spec.split("/", 1)[0].lower()


def _js_import_roots(content: str) -> set[str]:
    roots: set[str] = set()
    for pattern in _JS_PATTERNS:
        for match in pattern.finditer(content):
            root = _js_package_root(match.group(1))
            if root:
                roots.add(root)
    return roots


def build_unused_deps_report(project: ProjectContext, include_dev: bool = False) -> UnusedDependencyReport:
    report = UnusedDependencyReport()
    python_roots: set[str] = set()
    js_roots: set[str] = set()
    manifests = []
    for file in sorted(project.files, key=lambda item: item.path):
        path = _posix(file.path)
        kind = _manifest_kind(path)
        if kind:
            manifests.append((path, kind, file))
        if file.language == "python":
            report.python_files += 1
            try:
                python_roots |= _python_import_roots(file.content or file.preview or "")
            except (SyntaxError, ValueError, MemoryError) as exc:
                message = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
                report.errors.append({"path": path, "kind": "source", "error": message})
        elif file.language in {"javascript", "typescript"} or path.endswith(
            (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
        ):
            report.js_files += 1
            js_roots |= _js_import_roots(file.content or file.preview or "")

    report.manifests = len(manifests)
    for path, kind, file in manifests:
        content = file.content or file.preview or ""
        try:
            if kind == "pyproject":
                entries = _parse_pyproject(content)
                for group, requirement in entries:
                    name = _requirement_name(requirement)
                    if name:
                        report.declared.append(DeclaredDependency(name, path, group, requirement))
            elif kind == "requirements":
                group = _requirements_group(path)
                for requirement in _parse_requirements(content):
                    name = _requirement_name(requirement)
                    if name:
                        report.declared.append(DeclaredDependency(name, path, group, requirement))
            else:
                for group, name, version in _parse_package_json(content):
                    report.declared.append(DeclaredDependency(name, path, group, version))
        except (ValueError, OSError, UnicodeError) as exc:
            report.errors.append({"path": path, "kind": "manifest", "error": str(exc).splitlines()[0]})

    for dep in report.declared:
        if not _is_considered(dep, include_dev):
            continue
        report.considered += 1
        if _manifest_kind(dep.manifest) == "package":
            used = dep.name.lower() in js_roots
        else:
            used = bool(_python_candidates(dep.name) & python_roots)
        if not used:
            report.unused.append(dep)

    report.unused.sort(key=lambda item: (item.manifest, item.group, item.name.lower(), item.name))
    return report


def serialize_unused_deps(report: UnusedDependencyReport, root: str, include_dev: bool = False) -> dict:
    return {
        "root": root,
        "include_dev": include_dev,
        "unused": [
            {
                "name": item.name,
                "manifest": item.manifest,
                "group": item.group,
                "requirement": item.requirement,
            }
            for item in report.unused
        ],
        "counts": {
            "manifests": report.manifests,
            "declared": len(report.declared),
            "considered": report.considered,
            "unused": len(report.unused),
            "python_files": report.python_files,
            "js_files": report.js_files,
            "errors": len(report.errors),
        },
        "errors": report.errors,
    }
