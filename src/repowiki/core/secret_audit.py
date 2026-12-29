"""Static audit of hardcoded secret patterns in scanned text files.

Zero LLM calls: match common credential formats and literal password/secret
assignments line by line. Matched values are never included in the report.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .models import ProjectContext


@dataclass(frozen=True)
class SecretFinding:
    path: str
    line: int
    column: int
    kind: str
    identifier: str | None = None


@dataclass
class SecretReport:
    files_scanned: int = 0
    findings: list[SecretFinding] = field(default_factory=list)


_SPECIFIC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
)

_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|"
    r"client[_-]?secret|private[_-]?key)\b\s*[:=]\s*(['\"])([^'\"\n]{8,})\2"
)

_PLACEHOLDER_MARKERS = (
    "example",
    "placeholder",
    "dummy",
    "fake",
    "sample",
    "changeme",
    "change-me",
    "change_me",
    "your_",
    "your-",
    "xxxx",
    "****",
    "${",
    "{{",
    "<",
    ">",
)


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().lower()
    if not lowered or lowered in {"password", "passwd", "secret", "token", "api_key", "apikey", "none", "null", "undefined"}:
        return True
    if any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
        return True
    if lowered.isdigit():
        return True
    return len(set(lowered)) <= 2


def _scan_line(line: str, path: str, line_no: int) -> list[SecretFinding]:
    findings: list[SecretFinding] = []
    spans: list[tuple[int, int]] = []
    for kind, pattern in _SPECIFIC_PATTERNS:
        for match in pattern.finditer(line):
            value = match.group(0)
            if kind != "private-key" and _is_placeholder(value):
                continue
            if any(start <= match.start() < end for start, end in spans):
                continue
            findings.append(SecretFinding(path=path, line=line_no, column=match.start() + 1, kind=kind))
            spans.append((match.start(), match.end()))

    for match in _ASSIGNMENT_PATTERN.finditer(line):
        value = match.group(3)
        if _is_placeholder(value):
            continue
        value_start, value_end = match.start(3), match.end(3)
        if any(value_start < end and start < value_end for start, end in spans):
            continue
        findings.append(
            SecretFinding(
                path=path,
                line=line_no,
                column=match.start(1) + 1,
                kind="assigned-secret",
                identifier=match.group(1),
            )
        )
    return findings


def build_secret_report(project: ProjectContext) -> SecretReport:
    """Find common hardcoded secret patterns in the scanned text files."""
    report = SecretReport()
    for file in sorted(project.files, key=lambda item: item.path):
        content = file.content or file.preview or ""
        if not content:
            continue
        report.files_scanned += 1
        path = file.path.replace(os.sep, "/")
        for line_no, line in enumerate(content.splitlines(), 1):
            report.findings.extend(_scan_line(line, path, line_no))
    report.findings.sort(key=lambda entry: (entry.path, entry.line, entry.column, entry.kind))
    return report


def serialize_secrets(report: SecretReport, root: str) -> dict:
    """JSON-ready payload shared by the CLI and the API route."""
    kind_counts: dict[str, int] = {}
    for kind, _ in _SPECIFIC_PATTERNS:
        kind_counts[kind] = 0
    kind_counts["assigned-secret"] = 0
    for finding in report.findings:
        kind_counts[finding.kind] = kind_counts.get(finding.kind, 0) + 1
    return {
        "root": root,
        "counts": {
            "files_scanned": report.files_scanned,
            "findings": len(report.findings),
            "kinds": kind_counts,
        },
        "findings": [
            {
                "path": entry.path,
                "line": entry.line,
                "column": entry.column,
                "kind": entry.kind,
                "identifier": entry.identifier,
            }
            for entry in report.findings
        ],
        "notes": (
            "Scans scanned text files line by line for common credential formats and "
            "literal password, secret, token or API-key assignments. Placeholder values "
            "are skipped and matched values are never included in the report. "
            "Sensitive files such as .env are excluded by the scanner, and generated, "
            "dynamic or encoded credentials are not resolved; treat findings as a review shortlist."
        ),
    }
