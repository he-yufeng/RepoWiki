"""Static audit of TODO/FIXME markers in Python comments.

Zero LLM calls: tokenize scanned Python files and inspect COMMENT tokens.
Only the first marker in each comment is reported; strings, docstrings and
other languages are not scanned, and comment text is trimmed and capped.
"""

from __future__ import annotations

import io
import os
import re
import tokenize
from dataclasses import dataclass, field

from .models import ProjectContext

TODO_TAGS = ("TODO", "FIXME", "HACK", "XXX", "BUG")
_MARKER_RE = re.compile(r"\b(" + "|".join(TODO_TAGS) + r")\b")
_MAX_TEXT = 240


@dataclass(frozen=True)
class TodoFinding:
    path: str
    line: int
    column: int
    tag: str
    text: str


@dataclass
class TodoReport:
    python_files: int = 0
    files_analyzed: int = 0
    findings: list[TodoFinding] = field(default_factory=list)
    parse_errors: list[dict] = field(default_factory=list)


def _tokenize_error_line(error: Exception) -> int:
    line = getattr(error, "lineno", None)
    if isinstance(line, int) and line > 0:
        return line
    args = getattr(error, "args", ())
    if len(args) > 1 and isinstance(args[1], tuple) and args[1]:
        first = args[1][0]
        if isinstance(first, int) and first > 0:
            return first
    return 1


def build_todo_report(project: ProjectContext) -> TodoReport:
    """Collect TODO, FIXME, HACK, XXX and BUG markers from Python comments."""
    py_files = [file for file in project.files if file.language == "python"]
    report = TodoReport(python_files=len(py_files))
    for file in sorted(py_files, key=lambda item: item.path):
        path = file.path.replace(os.sep, "/")
        content = file.content or file.preview or ""
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(content).readline))
        except (tokenize.TokenError, IndentationError, SyntaxError, ValueError, MemoryError) as exc:
            report.parse_errors.append({
                "path": path,
                "line": _tokenize_error_line(exc),
                "error": "invalid Python syntax",
            })
            continue
        report.files_analyzed += 1
        for token in tokens:
            if token.type != tokenize.COMMENT:
                continue
            match = _MARKER_RE.search(token.string)
            if match is None:
                continue
            text = token.string[match.end():].strip().lstrip(":- ").strip()
            if len(text) > _MAX_TEXT:
                text = text[:_MAX_TEXT].rstrip() + "..."
            report.findings.append(
                TodoFinding(
                    path=path,
                    line=token.start[0],
                    column=token.start[1] + 1,
                    tag=match.group(1),
                    text=text,
                )
            )
    report.findings.sort(key=lambda entry: (entry.path, entry.line, entry.column))
    return report


def serialize_todos(report: TodoReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    tag_counts = {tag: 0 for tag in TODO_TAGS}
    for finding in report.findings:
        tag_counts[finding.tag] += 1
    return {
        "root": root,
        "counts": {
            "python_files": report.python_files,
            "files_analyzed": report.files_analyzed,
            "markers": len(report.findings),
            "tags": tag_counts,
            "parse_errors": len(report.parse_errors),
        },
        "findings": [
            {
                "path": entry.path,
                "line": entry.line,
                "column": entry.column,
                "tag": entry.tag,
                "text": entry.text,
            }
            for entry in report.findings
        ],
        "parse_errors": report.parse_errors,
        "notes": (
            "TODO, FIXME, HACK, XXX and BUG are matched case-sensitively as whole words "
            "in Python COMMENT tokens. Only the first marker in a comment is reported; "
            "the text after it is trimmed and capped at 240 characters. Strings, "
            "docstrings, other languages and markers without a # comment are not scanned."
        ),
    }
