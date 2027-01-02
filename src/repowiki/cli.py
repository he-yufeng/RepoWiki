"""repowiki command-line interface."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath, PureWindowsPath

import click
from rich.console import Console
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

from repowiki import __version__
from repowiki.config import Config, resolve_model
from repowiki.ingest.github import parse_git_url

console = Console()
err_console = Console(stderr=True)


def _is_url(s: str) -> bool:
    return s.startswith("http") or parse_git_url(s) is not None


@click.group()
@click.version_option(__version__, prog_name="repowiki")
def cli():
    """RepoWiki - generate wiki documentation for any codebase."""
    pass


@cli.command(name="map")
@click.argument("path")
@click.option("-n", "--top", default=50, show_default=True, help="Max entries to show")
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
def repo_map(path: str, top: int, fmt: str):
    """Print the repo map: files ranked by real dependency PageRank.

    Zero LLM calls, so it is fast and free. Built for agents: --json
    gives a prompt-ready ranked file list with language and line counts.
    """
    import json

    from repowiki.core.graph import DependencyGraph
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if _is_url(path):
        raise click.UsageError("map works on local directories only, not URLs")
    if top <= 0:
        raise click.UsageError("--top must be greater than zero")

    with console.status("[bold cyan]Mapping repository..."):
        report = ScanReport()
        files = scan_directory(path, report=report)
        project = ProjectContext(name=path, root=path, files=files)
        ranked = DependencyGraph.build_from_project(project).rank_files()

    if report.partial:
        err_console.print(f"[yellow]Partial coverage:[/] {report.summary_line()}")

    entries = [
        {
            "rank": i + 1,
            # scan paths are platform-native; the map is for agents and prompts,
            # so publish them in the canonical forward-slash form
            "path": p.replace(os.sep, "/"),
            "score": round(score, 6),
            "language": next((f.language for f in files if f.path == p), "unknown"),
            "lines": next((f.lines for f in files if f.path == p), 0),
        }
        for i, (p, score) in enumerate(ranked[:top])
    ]

    if fmt == "json":
        payload = {"root": path, "file_count": len(files), "entries": entries}
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        console.print_json(json.dumps(payload))
        return

    table = Table(title=f"Repo map: {path} ({len(files)} files)")
    table.add_column("#", justify="right", style="dim", width=5)
    table.add_column("Score", justify="right", width=8)
    table.add_column("Path")
    table.add_column("Lang", style="cyan", width=10)
    table.add_column("Lines", justify="right", width=7)
    peak = entries[0]["score"] if entries else 1.0
    for e in entries:
        rel = e["score"] / peak if peak else 0.0
        table.add_row(
            str(e["rank"]),
            f"{rel:.3f}",
            e["path"],
            e["language"],
            str(e["lines"]),
        )
    console.print(table)
    console.print(
        "[dim]Scores are PageRank over the real import graph, normalized to the "
        "top file. Feed `repowiki map --format json` to an agent for a "
        "prompt-ready reading order.[/dim]"
    )


def _scan_import_graph(repo: str):
    from repowiki.core.graph import DependencyGraph
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    report = ScanReport()
    files = scan_directory(repo, report=report)
    graph = DependencyGraph.build_from_project(ProjectContext(name=repo, root=repo, files=files))
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)
    return graph, report


@cli.command(name="graph")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def import_graph(repo: str, fmt: str):
    """Export every indexed file and resolved import edge, without LLM calls."""
    import json

    graph, report = _scan_import_graph(repo)
    snapshot = graph.import_snapshot()
    if fmt == "json":
        payload = {"root": repo, **snapshot}
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    files, edges = snapshot["files"], snapshot["edges"]
    plural = "" if len(edges) == 1 else "s"
    click.echo(f"{len(files)} files, {len(edges)} resolved import edge{plural}")
    for edge in edges:
        click.echo(f"  {edge['importer']} -> {edge['dependency']}")


@cli.command(name="relative-imports")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for unresolved targets, or 2 for incomplete analysis with none found.",
)
def relative_imports(repo: str, fmt: str, check: bool):
    """Find relative Python imports whose local module target is missing."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.relative_imports import (
        build_relative_import_report,
        serialize_relative_imports,
    )
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_relative_import_report(
        ProjectContext(name=repo, root=repo, files=files, coverage=scan_report)
    )
    if scan_report.partial:
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.errors:
        click.echo(
            f"Relative import parse skipped {error['path']}:{error['line']}: {error['error']}",
            err=True,
        )

    payload = serialize_relative_imports(report, repo)
    checked, unresolved = report.checked, report.unresolved
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif unresolved:
        click.echo(f"{len(unresolved)} unresolved relative import target(s) in {checked} checked:")
        for item in unresolved:
            click.echo(f"  {item['path']}:{item['line']}  {item['module']} -> {item['target']}")
    else:
        click.echo(f"No unresolved relative imports in {checked} checked target(s).")

    if check and unresolved:
        click.get_current_context().exit(1)
    if check and report.partial:
        click.get_current_context().exit(2)


@cli.command(name="testmap")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for known gaps, or 2 for partial coverage with no gaps.",
)
def test_map_report(repo: str, fmt: str, check: bool):
    """Map test imports to source files and report the two kinds of gaps."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.testmap import build_test_map, serialize_test_map

    report = ScanReport()
    files = scan_directory(repo, report=report)
    test_map = build_test_map(ProjectContext(name=repo, root=repo, files=files))
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)

    payload = serialize_test_map(test_map, repo)
    sources = payload["sources"]
    untested_sources = payload["untested_sources"]
    unreferencing_tests = payload["unreferencing_tests"]
    if fmt == "json":
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        click.echo(f"{len(sources)} source file(s) with direct test imports")
        for source in sources:
            click.echo(source["path"])
            for test in source["tests"]:
                symbols = ", ".join(test["symbols"])
                click.echo(f"  {test['path']}" + (f" ({symbols})" if symbols else ""))
        click.echo(f"No test imports: {len(untested_sources)} source file(s)")
        for path in untested_sources:
            click.echo(f"  {path}")
        click.echo(f"Tests with no product imports: {len(unreferencing_tests)}")
        for path in unreferencing_tests:
            click.echo(f"  {path}")
        click.echo("Static import reach only, not a coverage claim.")

    has_gaps = bool(test_map.untested_sources or test_map.unreferencing_tests)
    if check and has_gaps:
        click.get_current_context().exit(1)
    if check and report.partial:
        click.get_current_context().exit(2)


@cli.command(name="dead-code")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for unreferenced definitions, or 2 for incomplete analysis with none found.",
)
def dead_code_report(repo: str, fmt: str, check: bool):
    """List top-level Python functions and classes with no static references."""
    import json

    from repowiki.core.deadcode import build_dead_code_report, serialize_dead_code
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    code_report = build_dead_code_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in code_report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if code_report.parse_errors:
        partial.append(f"{len(code_report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_dead_code(code_report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif payload["unreferenced"]:
        click.echo(
            f"{payload['counts']['unreferenced']} unreferenced top-level definition(s) across "
            f"{payload['counts']['definitions']} definition(s) in "
            f"{payload['counts']['python_files']} Python file(s):"
        )
        for item in payload["unreferenced"]:
            click.echo(f"  {item['path']}:{item['line']}  {item['kind']} {item['name']}")
        click.echo(
            "Static Python name references only; decorated definitions count as used, "
            "tests are not candidates, and dynamic lookup or plugin entry points are not followed."
        )
    else:
        click.echo(
            f"No unreferenced top-level definitions in {payload['counts']['definitions']} "
            f"definition(s) across {payload['counts']['python_files']} Python file(s)."
        )
        click.echo(
            "Static Python name references only; decorated definitions count as used, "
            "tests are not candidates, and dynamic lookup or plugin entry points are not followed."
        )

    if check and payload["unreferenced"]:
        click.get_current_context().exit(1)
    if check and partial:
        click.get_current_context().exit(2)


@cli.command(name="dead-modules")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for unimported modules, or 2 for incomplete coverage with none found.",
)
def dead_modules_report(repo: str, fmt: str, check: bool):
    """List scanned Python modules that no other scanned file imports."""
    import json

    from repowiki.core.deadmodules import build_dead_module_report, serialize_dead_modules
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_dead_module_report(ProjectContext(name=repo, root=repo, files=files))
    payload = serialize_dead_modules(report, repo)
    if scan_report.partial:
        payload["partial_coverage"] = scan_report.summary_line()
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)

    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif payload["candidates"]:
        click.echo(
            f"{payload['counts']['candidates']} unimported module(s) across "
            f"{payload['counts']['python_files']} Python file(s):"
        )
        for path in payload["candidates"]:
            click.echo(f"  {path}")
        click.echo(
            "Static import edges only; initializers, tests and entry points are skipped, "
            "and dynamic loading or plugin registration is not followed."
        )
    else:
        click.echo(
            f"No unimported modules across {payload['counts']['python_files']} Python file(s)."
        )
        click.echo(
            "Static import edges only; initializers, tests and entry points are skipped, "
            "and dynamic loading or plugin registration is not followed."
        )

    if check and payload["candidates"]:
        click.get_current_context().exit(1)
    if check and scan_report.partial:
        click.get_current_context().exit(2)


@cli.command(name="inheritance")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
def inheritance_report(repo: str, fmt: str):
    """List Python classes and the scanned classes they inherit from."""
    import json

    from repowiki.core.inheritance import build_inheritance_report, serialize_inheritance
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_inheritance_report(ProjectContext(name=repo, root=repo, files=files))
    payload = serialize_inheritance(report, repo)
    if scan_report.partial:
        payload["partial_coverage"] = scan_report.summary_line()
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)

    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    edges = [
        (f"{entry['path']}:{entry['qualified_name']}", base)
        for entry in payload["classes"]
        for base in entry["resolved_bases"]
    ]
    if edges:
        click.echo(
            f"Local class inheritance across {payload['counts']['python_files']} Python file(s):"
        )
        for child, base in edges:
            click.echo(f"  {child} -> {base}")
    else:
        click.echo(
            f"No resolved local class inheritance across "
            f"{payload['counts']['python_files']} Python file(s)."
        )
    click.echo(
        f"Unresolved base expressions: {payload['counts']['unresolved_bases']} "
        "(third-party, dynamic, or not imported)."
    )
    if payload["parse_errors"]:
        click.echo(
            f"Parse errors: {len(payload['parse_errors'])} file(s) skipped.", err=True
        )


@cli.command(name="complexity")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--min-complexity", type=int, default=1, show_default=True)
@click.option("--limit", type=int, default=50, show_default=True)
def complexity_report(repo: str, fmt: str, min_complexity: int, limit: int):
    """Rank Python functions by cyclomatic complexity without LLM calls."""
    import json

    from repowiki.core.complexity import build_complexity_report, serialize_complexity
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if min_complexity < 1:
        raise click.UsageError("--min-complexity must be greater than zero")
    if limit < 1:
        raise click.UsageError("--limit must be greater than zero")
    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_complexity_report(ProjectContext(name=repo, root=repo, files=files))
    payload = serialize_complexity(
        report,
        repo,
        min_complexity=min_complexity,
        limit=limit,
    )
    if scan_report.partial:
        payload["partial_coverage"] = scan_report.summary_line()
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    if payload["parse_errors"]:
        click.echo(f"Parse errors: {len(payload['parse_errors'])} file(s) skipped.", err=True)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    click.echo(
        f"{payload['counts']['matched']} matching function(s), "
        f"showing {payload['counts']['reported']} of {payload['counts']['functions']} total:"
    )
    for entry in payload["functions"]:
        click.echo(
            f"  {entry['path']}:{entry['line']} {entry['qualified_name']}  "
            f"complexity={entry['complexity']}"
        )
    if not payload["functions"]:
        click.echo("  none")
    click.echo("Decision-point count per function, not a maintainability score.")


@cli.command(name="docstrings")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 below --min-coverage, or 2 for incomplete analysis with coverage met.",
)
@click.option(
    "--min-coverage",
    type=int,
    default=None,
    help="With --check, required docstring coverage percent (0-100, default 100).",
)
def docstring_report(repo: str, fmt: str, check: bool, min_coverage: int | None):
    """Report docstring coverage for public Python modules and definitions."""
    import json

    from repowiki.core.docstrings import build_docstring_report, serialize_docstrings
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if min_coverage is not None and not check:
        raise click.UsageError("--min-coverage requires --check")
    threshold = 100 if min_coverage is None else min_coverage
    if check and not 0 <= threshold <= 100:
        raise click.UsageError("--min-coverage must be between 0 and 100")

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_docstring_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_docstrings(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        percent = counts["coverage"] * 100
        click.echo(
            f"Docstring coverage: {percent:.1f}% ({counts['documented']} of {counts['total']} "
            f"documented) across {counts['files_analyzed']} Python file(s):"
        )
        if payload["missing"]:
            for item in payload["missing"]:
                click.echo(f"  {item['path']}:{item['line']}  [{item['kind']}] {item['name']}")
        else:
            click.echo("  No missing docstrings.")
        click.echo(payload["notes"])

    if check:
        counts = payload["counts"]
        if counts["total"] and counts["documented"] * 100 < threshold * counts["total"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="annotations")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 below --min-coverage, or 2 for incomplete analysis with coverage met.",
)
@click.option(
    "--min-coverage",
    type=int,
    default=None,
    help="With --check, required annotation coverage percent (0-100, default 100).",
)
def annotation_report(repo: str, fmt: str, check: bool, min_coverage: int | None):
    """Report Python type-annotation coverage for functions and methods."""
    import json

    from repowiki.core.annotations import build_annotation_report, serialize_annotations
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if min_coverage is not None and not check:
        raise click.UsageError("--min-coverage requires --check")
    threshold = 100 if min_coverage is None else min_coverage
    if check and not 0 <= threshold <= 100:
        raise click.UsageError("--min-coverage must be between 0 and 100")

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_annotation_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_annotations(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        percent = counts["coverage"] * 100
        click.echo(
            f"Type annotation coverage: {percent:.1f}% ({counts['annotated']} of {counts['total']} "
            f"annotations) across {counts['files_analyzed']} Python file(s):"
        )
        if payload["missing"]:
            for item in payload["missing"]:
                missing = [*item["missing_parameters"]]
                if item["missing_return"]:
                    missing.append("return")
                click.echo(
                    f"  {item['path']}:{item['line']}  [{item['kind']}] {item['name']}  "
                    f"missing: {', '.join(missing)}"
                )
        else:
            click.echo("  No missing type annotations.")
        click.echo(payload["notes"])

    if check:
        counts = payload["counts"]
        if counts["total"] and counts["annotated"] * 100 < threshold * counts["total"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="todos")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def todo_audit(repo: str, fmt: str):
    """Audit Python comments for TODO, FIXME, HACK, XXX and BUG markers."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.todos import build_todo_report, serialize_todos

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_todo_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_todos(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No TODO, FIXME, HACK, XXX or BUG markers found in "
                f"{counts['files_analyzed']} Python file(s)."
            )
        else:
            click.echo(
                f"TODO markers: {counts['markers']} marker(s) across "
                f"{counts['files_analyzed']} Python file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['tag']}]  {item['text']}"
                )
        click.echo(payload["notes"])


@cli.command(name="exceptions")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def exception_report(repo: str, fmt: str):
    """Audit Python exception handlers for bare, broad and pass-only catches."""
    import json

    from repowiki.core.exceptions import build_exception_report, serialize_exceptions
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_exception_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_exceptions(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        click.echo(
            f"Exception handling: {counts['handlers']} handler(s) across "
            f"{counts['files_analyzed']} Python file(s); {counts['flagged']} flagged "
            f"({counts['bare']} bare, {counts['broad']} broad, {counts['pass_only']} pass-only):"
        )
        if payload["findings"]:
            for item in payload["findings"]:
                source = "except:" if item["exception"] is None else f"except {item['exception']}:"
                click.echo(
                    f"  {item['path']}:{item['line']}  [{', '.join(item['kinds'])}]  {source}"
                )
        else:
            click.echo("  No bare, broad or pass-only handlers found.")
        click.echo(payload["notes"])


@cli.command(name="debuggers")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def debugger_audit(repo: str, fmt: str, check: bool):
    """Audit Python and JS/TS files for leftover debugger entry points."""
    import json

    from repowiki.core.debuggers import build_debugger_report, serialize_debuggers
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_debugger_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_debuggers(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No debugger entry points found in {counts['files_analyzed']} scanned file(s)."
            )
        else:
            click.echo(
                f"Debugger candidates: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned file(s):"
            )
            for item in payload["findings"]:
                click.echo(f"  {item['path']}:{item['line']}:{item['column']}  [{item['kind']}]")
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="mutable-defaults")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def mutable_defaults_audit(repo: str, fmt: str, check: bool):
    """Audit Python functions for mutable default arguments."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.mutable_defaults import (
        build_mutable_defaults_report,
        serialize_mutable_defaults,
    )
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_mutable_defaults_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_mutable_defaults(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No mutable default arguments found in {counts['files_analyzed']} scanned file(s)."
            )
        else:
            click.echo(
                f"Mutable default arguments: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['kind']}] {item['function']}({item['argument']})"
                )
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="unsafe-calls")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def unsafe_calls_audit(repo: str, fmt: str, check: bool):
    """Audit Python code for shell, eval/exec and unsafe deserialization calls."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.unsafe_calls import (
        build_unsafe_call_report,
        serialize_unsafe_calls,
    )

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_unsafe_call_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_unsafe_calls(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No unsafe call candidates found in {counts['files_analyzed']} scanned Python file(s)."
            )
        else:
            click.echo(
                f"Unsafe call candidates: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned Python file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['kind']}] {item['function']}"
                )
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="weak-hashes")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def weak_hashes_audit(repo: str, fmt: str, check: bool):
    """Audit Python code for md5 and sha1 hash constructors."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.weak_hashes import build_weak_hash_report, serialize_weak_hashes

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_weak_hash_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_weak_hashes(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No weak hash candidates found in {counts['files_analyzed']} scanned Python file(s)."
            )
        else:
            click.echo(
                f"Weak hash candidates: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned Python file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['algorithm']}] {item['function']}"
                )
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="identity-comparisons")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def identity_comparisons_audit(repo: str, fmt: str, check: bool):
    """Audit Python is / is not comparisons against literals."""
    import json

    from repowiki.core.identity_comparisons import (
        build_identity_comparison_report,
        serialize_identity_comparisons,
    )
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_identity_comparison_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_identity_comparisons(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No identity comparison candidates found in {counts['files_analyzed']} scanned Python file(s)."
            )
        else:
            click.echo(
                f"Identity comparison candidates: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned Python file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['operator']}] {item['kind']}"
                )
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="blocking-calls")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def blocking_calls_audit(repo: str, fmt: str, check: bool):
    """Audit synchronous blocking calls inside Python async functions."""
    import json

    from repowiki.core.blocking_calls import (
        build_blocking_call_report,
        serialize_blocking_calls,
    )
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_blocking_call_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_blocking_calls(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(
                f"No blocking async call candidates found in {counts['files_analyzed']} scanned Python file(s)."
            )
        else:
            click.echo(
                f"Blocking async call candidates: {counts['findings']} finding(s) across "
                f"{counts['files_analyzed']} scanned Python file(s):"
            )
            for item in payload["findings"]:
                click.echo(
                    f"  {item['path']}:{item['line']}:{item['column']}  "
                    f"[{item['kind']}] {item['callee']} in {item['function']}"
                )
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="secrets")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for findings, or 2 for partial coverage with none found")
def secret_audit(repo: str, fmt: str, check: bool):
    """Audit scanned text files for common hardcoded secret patterns."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.secret_audit import build_secret_report, serialize_secrets

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_secret_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)

    payload = serialize_secrets(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["findings"]:
            click.echo(f"No hardcoded secret patterns found in {counts['files_scanned']} scanned file(s).")
        else:
            click.echo(
                f"Secret candidates: {counts['findings']} finding(s) across "
                f"{counts['files_scanned']} scanned file(s):"
            )
            for item in payload["findings"]:
                line = f"  {item['path']}:{item['line']}:{item['column']}  [{item['kind']}]"
                if item["identifier"]:
                    line += f"  {item['identifier']}"
                click.echo(line)
        click.echo(payload["notes"])

    if check:
        if payload["findings"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="duplicates")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--min-lines", type=int, default=4, show_default=True)
@click.option("--limit", type=int, default=50, show_default=True)
def duplicate_report(repo: str, fmt: str, min_lines: int, limit: int):
    """Find identical Python function bodies shared by at least two files."""
    import json

    from repowiki.core.duplicates import build_duplicate_report, serialize_duplicates
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if min_lines < 1:
        raise click.UsageError("--min-lines must be greater than zero")
    if limit < 1:
        raise click.UsageError("--limit must be greater than zero")
    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_duplicate_report(ProjectContext(name=repo, root=repo, files=files))
    payload = serialize_duplicates(report, repo, min_lines=min_lines, limit=limit)
    if scan_report.partial:
        payload["partial_coverage"] = scan_report.summary_line()
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    if payload["parse_errors"]:
        click.echo(f"Parse errors: {len(payload['parse_errors'])} file(s) skipped.", err=True)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    total = payload["counts"]["duplicate_groups"]
    click.echo(f"{len(payload['groups'])} duplicate group(s) shown ({total} matched):")
    for group in payload["groups"]:
        click.echo(f"  {group['fingerprint']}  {group['lines']} compared line(s)")
        for entry in group["occurrences"]:
            click.echo(f"    {entry['path']}:{entry['line']} {entry['qualified_name']}")
    if not payload["groups"]:
        click.echo("  none")
    click.echo("Exact AST bodies without docstrings; review before refactoring.")


@cli.command(name="unused-imports")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for unused imports, or 2 for incomplete analysis with none found.",
)
def unused_imports_report(repo: str, fmt: str, check: bool):
    """List imported Python names with no static name load in their module."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.unusedimports import build_unused_import_report, serialize_unused_imports

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_unused_import_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if report.skipped_files:
        partial.append(f"{report.skipped_files} Python file(s) skipped for package init or star imports")

    payload = serialize_unused_imports(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif payload["unused"]:
        click.echo(
            f"{payload['counts']['unused']} unused import(s) across "
            f"{payload['counts']['imports']} import binding(s) in "
            f"{payload['counts']['python_files']} Python file(s):"
        )
        for item in payload["unused"]:
            click.echo(f"  {item['path']}:{item['line']}  {item['source']}  (bound as {item['name']})")
        click.echo(
            "Static Python name loads only; package initializers, star-import modules and "
            "try-block imports are skipped, and shadowing or dynamic lookup is not modelled."
        )
    else:
        click.echo(
            f"No unused imports in {payload['counts']['imports']} import binding(s) across "
            f"{payload['counts']['python_files']} Python file(s)."
        )
        click.echo(
            "Static Python name loads only; package initializers, star-import modules and "
            "try-block imports are skipped, and shadowing or dynamic lookup is not modelled."
        )

    if check and payload["unused"]:
        click.get_current_context().exit(1)
    if check and partial:
        click.get_current_context().exit(2)


@cli.command(name="unused-deps")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--include-dev",
    is_flag=True,
    help="Also check dev dependencies, optional-dependencies and requirements-dev files.",
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for unused dependency candidates, or 2 for incomplete analysis with none found.",
)
def unused_deps_report(repo: str, fmt: str, include_dev: bool, check: bool):
    """List declared PyPI/npm dependencies that scanned source never imports."""
    import json

    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.unuseddeps import build_unused_deps_report, serialize_unused_deps

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_unused_deps_report(
        ProjectContext(name=repo, root=repo, files=files), include_dev=include_dev
    )

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.errors:
        click.echo(f"Parse skipped {error['path']} ({error['kind']}): {error['error']}", err=True)
    if report.errors:
        partial.append(f"{len(report.errors)} file(s) could not be parsed")

    payload = serialize_unused_deps(report, repo, include_dev=include_dev)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if payload["unused"]:
            click.echo(
                f"{counts['unused']} declared dependency candidate(s) never imported "
                f"across {counts['manifests']} manifest(s) "
                f"({counts['considered']} considered of {counts['declared']} declared; "
                f"{counts['python_files']} Python file(s), {counts['js_files']} JS/TS file(s)):"
            )
            for item in payload["unused"]:
                click.echo(
                    f"  {item['manifest']} [{item['group']}] {item['name']}  ({item['requirement']})"
                )
        else:
            click.echo(
                f"No unused dependencies in {counts['considered']} considered declaration(s) "
                f"across {counts['manifests']} manifest(s) "
                f"({counts['python_files']} Python file(s), {counts['js_files']} JS/TS file(s))."
            )
        if payload["errors"]:
            click.echo(
                "Could not parse: "
                + ", ".join(f"{item['path']} ({item['kind']})" for item in payload["errors"])
            )
        click.echo(
            "Static import scan only; dynamic imports, plugin entry points, type packages and "
            "build-time configs are not modelled. Inspect each candidate before removing it."
        )

    if check and payload["unused"]:
        click.get_current_context().exit(1)
    if check and partial:
        click.get_current_context().exit(2)


@cli.command(name="env-vars")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--declared",
    "declared_file",
    type=click.Path(exists=True, dir_okay=False),
    help="Dotenv-style variable file or one-name-per-line list to compare against.",
)
@click.option(
    "--check",
    is_flag=True,
    help="With --declared, exit 1 for undeclared reads, or 2 for incomplete analysis with none found.",
)
def env_vars_report(repo: str, fmt: str, declared_file: str | None, check: bool):
    """List literal environment-variable reads in Python and JS/TS source."""
    import json

    from repowiki.core.envvars import (
        build_env_vars_report,
        read_declared_file,
        serialize_env_vars,
    )
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if check and declared_file is None:
        raise click.UsageError("--check requires --declared")

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_env_vars_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} file(s) could not be parsed")

    declared = read_declared_file(declared_file) if declared_file else None
    payload = serialize_env_vars(report, repo, declared=declared)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if payload["variables"]:
            click.echo(
                f"{counts['variables']} environment variable(s) read across "
                f"{counts['usages']} usage(s) in {counts['python_files']} Python file(s) "
                f"and {counts['js_files']} JS/TS file(s):"
            )
            for item in payload["variables"]:
                click.echo(f"  {item['name']}")
                for usage in item["usages"]:
                    click.echo(f"    {usage['path']}:{usage['line']}  [{usage['language']}] {usage['source']}")
        else:
            click.echo(
                f"No environment variable reads found in {counts['python_files']} Python file(s) "
                f"and {counts['js_files']} JS/TS file(s)."
            )
        if counts.get("dynamic_reads"):
            click.echo(f"Dynamic reads skipped: {counts['dynamic_reads']}")
        if declared is not None:
            if payload["undeclared"]:
                click.echo("Undeclared: " + ", ".join(payload["undeclared"]))
            else:
                click.echo(f"All {counts['variables']} read variable(s) are declared.")
        if payload["parse_errors"]:
            click.echo(
                "Could not parse: " + ", ".join(item["path"] for item in payload["parse_errors"])
            )
        click.echo(
            "Static literal reads only; dynamic names, computed access and JS/TS comments or "
            "strings are not resolved."
        )

    if check:
        if payload["undeclared"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="check-exports")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option(
    "--check",
    is_flag=True,
    help="Exit 1 for undefined exports, or 2 for incomplete analysis with none found.",
)
def check_exports_report(repo: str, fmt: str, check: bool):
    """Report names listed in literal Python __all__ lists but not defined in the module."""
    import json

    from repowiki.core.exports import build_check_exports_report, serialize_exports
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_check_exports_report(ProjectContext(name=repo, root=repo, files=files))

    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if report.skipped_files:
        partial.append(f"{report.skipped_files} Python file(s) skipped")

    payload = serialize_exports(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif payload["violations"]:
        click.echo(
            f"{payload['counts']['violations']} undefined exported name(s) in "
            f"{payload['counts']['modules_checked']} module __all__ list(s):"
        )
        for item in payload["violations"]:
            click.echo(f"  {item['path']}:{item['line']}: {item['name']}")
        click.echo(payload["notes"])
    else:
        click.echo(
            f"No undefined exported names in {payload['counts']['modules_checked']} "
            f"module __all__ list(s) across {payload['counts']['python_files']} Python file(s)."
        )
        click.echo(payload["notes"])

    if check and payload["violations"]:
        click.get_current_context().exit(1)
    if check and partial:
        click.get_current_context().exit(2)


@cli.command(name="trace")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("source")
@click.argument("target")
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def trace_imports(repo: str, source: str, target: str, fmt: str):
    """Follow imports from SOURCE to TARGET, using paths relative to REPO."""
    import json

    source, target = (path.replace(os.sep, "/") for path in (source, target))
    graph, report = _scan_import_graph(repo)
    try:
        path = graph.shortest_import_path(source, target)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc

    if fmt == "json":
        payload = {
            "source": source, "target": target, "path": path,
            "hops": len(path) - 1 if path is not None else None,
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif path is None:
        click.echo(f"No import path from {source} to {target} in the scanned graph.")
    else:
        click.echo(" -> ".join(path))


def _match_call_nodes(nodes, symbol: str) -> list[str]:
    """Match a qualified node, unique short name, or unique method name."""
    from repowiki.core.callgraph import match_call_nodes

    return match_call_nodes(nodes, symbol)


@cli.command(name="callers")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("symbol")
@click.option(
    "--transitive",
    is_flag=True,
    help="Also list indirect callers; each reachable caller reports one shortest witness path.",
)
@click.option(
    "--depth",
    type=click.IntRange(min=1),
    help="With --transitive, only include callers within this many hops.",
)
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def static_callers(repo: str, symbol: str, transitive: bool, depth: int | None, fmt: str):
    """List static callers of file.py:func or file.py:Class.method.

    Without --transitive, only direct callers are listed. With --transitive,
    every caller that reaches the symbol through calls is listed nearest
    first with one shortest witness path; --depth bounds the hop count.
    """
    import json

    if depth is not None and not transitive:
        raise click.UsageError("--depth requires --transitive")

    from repowiki.core.callgraph import build_call_graph, transitive_callers
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    report = ScanReport()
    files = scan_directory(repo, report=report)
    project = ProjectContext(name=repo, root=repo, files=files)
    edges, nodes = build_call_graph(project, cap=False)
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)

    symbol = symbol.replace("\\", "/")
    matches = _match_call_nodes(nodes, symbol)
    if not matches:
        raise click.UsageError(f"Symbol not found in the scanned Python call graph: {symbol}")
    if len(matches) > 1:
        candidates = ", ".join(sorted(matches))
        raise click.UsageError(f"Symbol is ambiguous; use a qualified node: {candidates}")
    selected = matches[0]

    if transitive:
        chains = transitive_callers(edges, selected, max_depth=depth)
        if fmt == "json":
            payload = {
                "symbol": selected,
                "callers": [
                    {"caller": caller, "hops": len(path) - 1, "path": path}
                    for caller, path in chains
                ],
            }
            if report.partial:
                payload["partial_coverage"] = report.summary_line()
            click.echo(json.dumps(payload, ensure_ascii=False))
            return
        scope = f" within {depth} hop(s)" if depth is not None else ""
        if not chains:
            click.echo(f"No static callers for {selected}{scope} in the scanned Python call graph.")
            return
        click.echo(f"Transitive static callers of {selected}{scope} (nearest first):")
        for caller, path in chains:
            click.echo(f"  {len(path) - 1}  {caller}")
            click.echo(f"     {' -> '.join(path)}")
        return

    callers = sorted(source for source, targets in edges.items() if selected in targets)

    if fmt == "json":
        payload = {"symbol": selected, "callers": callers}
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return
    if not callers:
        click.echo(f"No static callers for {selected} in the scanned Python call graph.")
    else:
        click.echo(f"Direct static callers of {selected}:")
        for caller in callers:
            click.echo(f"  {caller}")


@cli.command(name="callees")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("symbol")
@click.option(
    "--transitive",
    is_flag=True,
    help="Also list indirect callees; each reachable callee reports one shortest witness path.",
)
@click.option(
    "--depth",
    type=click.IntRange(min=1),
    help="With --transitive, only include callees within this many hops.",
)
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def static_callees(repo: str, symbol: str, transitive: bool, depth: int | None, fmt: str):
    """List static callees of file.py:func or file.py:Class.method.

    Without --transitive, only direct callees are listed. With --transitive,
    every callee reachable from the symbol is listed nearest first with one
    shortest witness path from the symbol to that callee; --depth bounds it.
    """
    import json

    if depth is not None and not transitive:
        raise click.UsageError("--depth requires --transitive")

    from repowiki.core.callgraph import build_call_graph, transitive_callees
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    report = ScanReport()
    files = scan_directory(repo, report=report)
    project = ProjectContext(name=repo, root=repo, files=files)
    edges, nodes = build_call_graph(project, cap=False)
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)

    symbol = symbol.replace("\\", "/")
    matches = _match_call_nodes(nodes, symbol)
    if not matches:
        raise click.UsageError(f"Symbol not found in the scanned Python call graph: {symbol}")
    if len(matches) > 1:
        candidates = ", ".join(sorted(matches))
        raise click.UsageError(f"Symbol is ambiguous; use a qualified node: {candidates}")
    selected = matches[0]

    if transitive:
        chains = transitive_callees(edges, selected, max_depth=depth)
        if fmt == "json":
            payload = {
                "symbol": selected,
                "callees": [
                    {"callee": callee, "hops": len(path) - 1, "path": path}
                    for callee, path in chains
                ],
            }
            if report.partial:
                payload["partial_coverage"] = report.summary_line()
            click.echo(json.dumps(payload, ensure_ascii=False))
            return
        scope = f" within {depth} hop(s)" if depth is not None else ""
        if not chains:
            click.echo(f"No static callees for {selected}{scope} in the scanned Python call graph.")
            return
        click.echo(f"Transitive static callees of {selected}{scope} (nearest first):")
        for callee, path in chains:
            click.echo(f"  {len(path) - 1}  {callee}")
            click.echo(f"     {' -> '.join(path)}")
        return

    callees = sorted(edges.get(selected, set()))

    if fmt == "json":
        payload = {"symbol": selected, "callees": callees}
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return
    if not callees:
        click.echo(f"No static callees for {selected} in the scanned Python call graph.")
    else:
        click.echo(f"Direct static callees of {selected}:")
        for callee in callees:
            click.echo(f"  {callee}")


@cli.command(name="callpath")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("source")
@click.argument("target")
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def static_call_path(repo: str, source: str, target: str, fmt: str):
    """Follow static calls from SOURCE to TARGET in the scanned Python graph."""
    import json

    import networkx as nx

    from repowiki.core.callgraph import build_call_graph
    from repowiki.core.graph import shortest_path
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    report = ScanReport()
    files = scan_directory(repo, report=report)
    project = ProjectContext(name=repo, root=repo, files=files)
    edges, nodes = build_call_graph(project, cap=False)
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)

    selected = []
    for role, symbol in (("Source", source), ("Target", target)):
        symbol = symbol.replace("\\", "/")
        matches = _match_call_nodes(nodes, symbol)
        if not matches:
            raise click.UsageError(f"{role} not found in the scanned Python call graph: {symbol}")
        if len(matches) > 1:
            candidates = ", ".join(sorted(matches))
            raise click.UsageError(f"{role} is ambiguous; use a qualified node: {candidates}")
        selected.append(matches[0])
    source, target = selected

    graph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from(
        (caller, callee) for caller, callees in edges.items() for callee in callees
    )
    path = shortest_path(graph, source, target)

    if fmt == "json":
        payload = {
            "source": source, "target": target, "path": path,
            "hops": len(path) - 1 if path is not None else None,
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return
    if path is None:
        click.echo(f"No static call path from {source} to {target} in the scanned Python graph.")
    else:
        click.echo(" -> ".join(path))


@cli.command(name="call-cycles")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for a cycle, or 2 for partial coverage with no cycle found")
def call_cycles_audit(repo: str, fmt: str, check: bool):
    """Report static call cycles and one closed witness path per group."""
    import json

    from repowiki.core.call_cycles import build_call_cycle_report, serialize_call_cycles
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    scan_report = ScanReport()
    files = scan_directory(repo, report=scan_report)
    report = build_call_cycle_report(ProjectContext(name=repo, root=repo, files=files))
    partial = []
    if scan_report.partial:
        partial.append(scan_report.summary_line())
        click.echo(f"Partial coverage: {scan_report.summary_line()}", err=True)
    for error in report.parse_errors:
        click.echo(f"Python parse skipped {error['path']}: {error['error']}", err=True)
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")

    payload = serialize_call_cycles(report, repo)
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        counts = payload["counts"]
        if not payload["cycles"]:
            click.echo(
                f"No static call cycles found in {counts['files_analyzed']} scanned Python file(s)."
            )
        else:
            click.echo(
                f"Static call cycles: {counts['cycles']} cycle(s) across "
                f"{counts['files_analyzed']} scanned Python file(s):"
            )
            for cycle in payload["cycles"]:
                click.echo("  " + ", ".join(cycle["functions"]))
                click.echo("    " + " -> ".join(cycle["witness"]))
        click.echo(payload["notes"])

    if check:
        if payload["cycles"]:
            click.get_current_context().exit(1)
        if partial:
            click.get_current_context().exit(2)


@cli.command(name="dataflow")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option(
    "--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True
)
def static_dataflow(repo: str, fmt: str):
    """List which functions create and receive each project class.

    Uses the same deterministic Python AST as the wiki data-flow diagram:
    constructor calls and return annotations mark producers, parameter
    annotations mark consumers. Zero LLM calls.
    """
    import json

    from repowiki.core.dataflow import build_dataflow_edges, class_flows
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    report = ScanReport()
    files = scan_directory(repo, report=report)
    project = ProjectContext(name=repo, root=repo, files=files)
    edges = build_dataflow_edges(project, cap=False)
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)

    flows = class_flows(edges)
    if fmt == "json":
        payload = {
            "root": repo,
            "classes": [
                {
                    "class": flow.node,
                    "producers": list(flow.producers),
                    "consumers": list(flow.consumers),
                }
                for flow in flows
            ],
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return
    if not flows:
        click.echo("No static data-flow edges in the scanned Python graph.")
        return
    click.echo("Data flow through project classes (producers create; consumers receive):")
    for flow in flows:
        click.echo(f"  {flow.node}")
        if flow.producers:
            click.echo(f"    producers: {', '.join(flow.producers)}")
        if flow.consumers:
            click.echo(f"    consumers: {', '.join(flow.consumers)}")


@cli.command(name="symbols")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("query")
@click.option("--kind", type=click.Choice(["class", "function", "method"]), default=None)
@click.option("--limit", default=50, type=click.IntRange(1, 200), show_default=True)
@click.option(
    "--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True
)
def symbol_search(repo: str, query: str, kind: str | None, limit: int, fmt: str):
    """Search Python definitions and signatures without making LLM calls."""
    import json

    from repowiki.core.models import ScanReport
    from repowiki.core.scanner import scan_directory
    from repowiki.core.symbols import collect_symbols

    if not query.strip():
        raise click.UsageError("QUERY must not be empty")
    report = ScanReport()
    files = scan_directory(repo, report=report)
    matches, errors = collect_symbols(files, query=query, kind=kind)
    shown = matches[:limit]
    if report.partial:
        click.echo(f"Partial coverage: {report.summary_line()}", err=True)
    for error in errors:
        click.echo(f"Symbol parse skipped {error['path']}: {error['error']}", err=True)

    if fmt == "json":
        payload = {
            "root": repo,
            "query": query,
            "total": len(matches),
            "count": len(shown),
            "truncated": len(shown) < len(matches),
            "symbols": shown,
        }
        if errors:
            payload["errors"] = errors
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    click.echo(f"{len(matches)} symbol(s) matching {query!r}")
    for row in shown:
        click.echo(f"{row['path']}:{row['line']}  {row['signature']}")
    if len(shown) < len(matches):
        click.echo(f"... {len(matches) - len(shown)} more; raise --limit to see them")


@cli.command(name="cycles")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option("--check", is_flag=True, help="Exit 1 for a cycle, or 2 for partial coverage with no cycle found.")
def import_cycles(repo: str, fmt: str, check: bool):
    """Report circular imports and a real path around each group."""
    import json

    graph, report = _scan_import_graph(repo)
    cycles = graph.import_cycles()
    if fmt == "json":
        payload = {"cycles": [{"files": members, "witness": path} for members, path in cycles]}
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif cycles:
        click.echo(f"{len(cycles)} circular import group(s):")
        for members, path in cycles:
            click.echo("  " + ", ".join(members))
            click.echo("    " + " -> ".join(path))
    else:
        click.echo("No circular imports found in the scanned import graph.")

    if check and cycles:
        click.get_current_context().exit(1)
    if check and report.partial:
        click.get_current_context().exit(2)


def _github_origin(repo: str) -> tuple[str, str] | None:
    """(owner, repo) when the checkout's origin is a GitHub URL."""
    from repowiki.core.github_history import github_origin

    return github_origin(repo)


@cli.command(name="hotspots")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--limit", type=click.IntRange(min=1), default=20, show_default=True)
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option(
    "--github-history",
    is_flag=True,
    help="With thin local history, count commits through the origin's GitHub API (bounded).",
)
@click.option(
    "--since",
    metavar="WINDOW",
    help="Only count commits since YYYY-MM-DD or a day window such as 30d.",
)
def churn_hotspots(repo: str, limit: int, fmt: str, github_history: bool, since: str | None):
    """Rank files by commit churn weighted by direct importers.

    A file that changes often is likely to break next; a file that many
    modules import is expensive when it does. The score multiplies the two
    so stable foundations and noisy docs do not crowd the list. Needs at
    least 10 commits of local history; --github-history asks the origin's
    GitHub API for up to 10 files when that history is missing. --since
    limits both sources to the same UTC window. Zero LLM calls either way.
    """
    import json

    from repowiki.core.churn import MIN_CHURN_COMMITS
    from repowiki.core.hotspots import build_hotspot_report, normalize_since

    try:
        since_value = normalize_since(since) if since is not None else None
    except ValueError as error:
        raise click.UsageError(f"invalid --since value {since!r}: {error}") from error
    graph, report = _scan_import_graph(repo)
    github_repo = _github_origin(repo) if github_history else None
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    hotspots = build_hotspot_report(
        repo, graph, limit=limit, github_repo=github_repo, token=token, since=since_value
    )
    if fmt == "json":
        payload = {
            "root": repo,
            "commits": hotspots.commits,
            "source": hotspots.source,
            "available": hotspots.available,
            "entries": [
                {
                    "path": entry.path,
                    "touches": entry.touches,
                    "importers": entry.importers,
                    "score": entry.score,
                }
                for entry in hotspots.entries
            ],
        }
        if hotspots.since is not None:
            payload["since"] = hotspots.since
        if hotspots.source == "github":
            payload["queried_files"] = hotspots.queried_files
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    window = f" since {hotspots.since}" if hotspots.since is not None else ""
    if not hotspots.available:
        click.echo(
            f"History is too thin for a stable ranking: {hotspots.commits} commits "
            f"scanned{window}; hotspots need at least {MIN_CHURN_COMMITS}."
        )
        if github_history:
            if github_repo is None:
                click.echo("No GitHub origin is available for --github-history.")
            else:
                click.echo("GitHub history is unavailable; keeping the thin-history result.")
        return
    if not hotspots.entries:
        click.echo("No churn ranked against the scanned import graph.")
        return
    if hotspots.source == "github":
        click.echo(
            f"{len(hotspots.entries)} hotspot(s) from GitHub commit counts for "
            f"{hotspots.queried_files} files{window} (score = touches * (1 + direct importers)):"
        )
    else:
        click.echo(
            f"{len(hotspots.entries)} hotspot(s) across {hotspots.commits} commits{window} "
            f"(score = touches * (1 + direct importers)):"
        )
    for entry in hotspots.entries:
        click.echo(
            f"  {entry.score:>5}  {entry.touches:>4} touches  "
            f"{entry.importers:>3} importers  {entry.path}"
        )


@cli.command(name="owners")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--limit", type=click.IntRange(min=1, max=100), default=20, show_default=True)
@click.option("--per-file", type=click.IntRange(min=1, max=10), default=3, show_default=True)
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
@click.option(
    "--since",
    metavar="WINDOW",
    help="Only count commits since YYYY-MM-DD or a day window such as 30d.",
)
def file_owners(repo: str, limit: int, per_file: int, fmt: str, since: str | None):
    """Rank scanned files and authors by local commit count.

    One bounded `git log` pass reads the authors of commits that touched
    scanned files. The report is a shortlist of git commit authors for
    finding who to ask, not CODEOWNERS; repositories without usable local
    history return available=false. Zero LLM calls, no network.
    """
    import json

    from repowiki.core.hotspots import normalize_since
    from repowiki.core.owners import build_owners_report, serialize_owners

    try:
        since_value = normalize_since(since) if since is not None else None
    except ValueError as error:
        raise click.UsageError(f"invalid --since value {since!r}: {error}") from error
    graph, report = _scan_import_graph(repo)
    owners = build_owners_report(
        repo,
        paths=list(graph.graph.nodes),
        since=since_value,
        limit=limit,
        per_file=per_file,
    )
    payload = serialize_owners(owners, repo)
    if report.partial:
        payload["partial_coverage"] = report.summary_line()
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    window = f" since {payload['since']}" if "since" in payload else ""
    if not payload["available"]:
        if "since" in payload:
            click.echo(f"No commits in the requested window since {payload['since']}.")
        else:
            click.echo("No usable local git history for ownership.")
        return
    if not payload["files"]:
        click.echo(f"No scanned files in {payload['commits']} commit(s){window}.")
        return
    click.echo(f"{len(payload['files'])} file(s) across {payload['commits']} commit(s){window}:")
    for entry in payload["files"]:
        owners_text = ", ".join(
            f"{owner['name']} ({owner['commits']})" for owner in entry["owners"]
        )
        click.echo(f"  {entry['commits']:>4}  {entry['path']}  {owners_text}")


@cli.command(name="coupling")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def module_coupling(repo: str, fmt: str):
    """Report afferent/efferent coupling and instability per module.

    Modules are the groups used by the Mermaid module diagram. Ca counts
    other modules importing this one, Ce counts other modules it imports,
    and instability is Ce / (Ca + Ce): near 0 marks a stable core, near 1
    an unstable edge. Modules sort most unstable first. Zero LLM calls.
    """
    import json

    from repowiki.core.coupling import build_coupling_report, serialize_coupling

    graph, report = _scan_import_graph(repo)
    coupling = build_coupling_report(repo, graph)
    payload = serialize_coupling(coupling)
    if report.partial:
        payload["partial_coverage"] = report.summary_line()
    if fmt == "json":
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    counts = payload["counts"]
    if not payload["modules"]:
        click.echo("No modules in the scanned import graph.")
        return
    click.echo(
        f"{counts['modules']} module(s), {counts['files']} file(s), "
        f"{counts['inter_module_edges']} inter-module edge(s) "
        "(Ca = modules importing it, Ce = modules it imports):"
    )
    for entry in payload["modules"]:
        click.echo(
            f"  {entry['module']:<20} files={entry['files']:>4}  "
            f"Ca={entry['afferent']:>3}  Ce={entry['efferent']:>3}  "
            f"instability={entry['instability']:.4f}"
        )


def _import_scope(value: str) -> str:
    scope = PurePosixPath(value.replace("\\", "/"))
    if not scope.parts or scope.is_absolute() or PureWindowsPath(value).drive or ".." in scope.parts:
        raise click.UsageError(f"Expected a repo-relative file or directory, got {value!r}")
    return scope.as_posix()


def _read_import_rules(path: str) -> list[tuple[str, str]]:
    import json

    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise click.UsageError(f"invalid rules file {path!r}: {exc}") from exc
    if not isinstance(payload, list) or not payload:
        raise click.UsageError("rules file must contain a non-empty JSON array")

    rules = []
    seen = set()
    for index, item in enumerate(payload, 1):
        if not isinstance(item, dict) or set(item) != {"from", "to"}:
            raise click.UsageError(f"rule {index} must contain only 'from' and 'to'")
        source, target = item["from"], item["to"]
        if not isinstance(source, str) or not isinstance(target, str):
            raise click.UsageError(f"rule {index} requires string 'from' and 'to' values")
        source, target = _import_scope(source), _import_scope(target)
        if (source, target) in seen:
            raise click.UsageError(f"rule {index} duplicates {source!r} -> {target!r}")
        seen.add((source, target))
        rules.append((source, target))
    return rules


@cli.command(name="check-imports")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.option("--from", "source", metavar="PATH", help="Repo-relative importer file or directory.")
@click.option("--to", "target", metavar="PATH", help="Repo-relative dependency file or directory.")
@click.option("--rules", "rules_path", type=click.Path(exists=True, dir_okay=False), help="JSON array of from/to rules to check in one scan.")
@click.option("--transitive", is_flag=True, help="Also reject indirect chains; each violating file reports one shortest import path.")
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def check_imports(repo: str, source: str | None, target: str | None, rules_path: str | None, transitive: bool, fmt: str):
    """Reject direct imports across path boundaries.

    With --transitive, files that reach the boundary through intermediate
    modules are violations too. Exits 1 when a violation is found, or 2 if
    the check is incomplete or invalid.
    """
    import json

    if rules_path is not None:
        if source is not None or target is not None:
            raise click.UsageError("--rules and --from/--to are mutually exclusive")
        rules = _read_import_rules(rules_path)
    else:
        if source is None or target is None:
            raise click.UsageError("check-imports requires --from and --to unless --rules is used")
        rules = [(_import_scope(source), _import_scope(target))]

    graph, report = _scan_import_graph(repo)
    results = []
    for rule_source, rule_target in rules:
        try:
            if transitive:
                chains = graph.transitive_imports_between(rule_source, rule_target)
            else:
                chains = [[importer, dependency] for importer, dependency in graph.direct_imports_between(rule_source, rule_target)]
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc
        results.append((rule_source, rule_target, chains))

    def violation_payload(chain: list[str]) -> dict:
        item = {"importer": chain[0], "dependency": chain[-1]}
        if transitive:
            item["path"] = chain
        return item

    kind = "import chain" if transitive else "direct import"

    if rules_path is None:
        rule_source, rule_target, violations = results[0]
        if fmt == "json":
            payload = {
                "from": rule_source, "to": rule_target,
                "violations": [violation_payload(chain) for chain in violations],
            }
            if report.partial:
                payload["partial_coverage"] = report.summary_line()
            click.echo(json.dumps(payload, ensure_ascii=False))
        elif violations:
            click.echo(f"{len(violations)} {kind} violation(s):")
            for chain in violations:
                click.echo("  " + " -> ".join(chain))
        else:
            click.echo(f"No {kind}s from {rule_source} to {rule_target} found in the scanned graph.")
        if violations:
            click.get_current_context().exit(1)
        if report.partial:
            click.get_current_context().exit(2)
        return

    any_violations = any(violations for _, _, violations in results)
    if fmt == "json":
        payload = {
            "rules": [
                {
                    "from": rule_source, "to": rule_target,
                    "violations": [violation_payload(chain) for chain in violations],
                }
                for rule_source, rule_target, violations in results
            ],
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
    else:
        for rule_source, rule_target, violations in results:
            if violations:
                click.echo(f"{rule_source} -> {rule_target}: {len(violations)} {kind} violation(s)")
                for chain in violations:
                    click.echo("  " + " -> ".join(chain))
            else:
                click.echo(f"{rule_source} -> {rule_target}: no {kind}s found")

    if any_violations:
        click.get_current_context().exit(1)
    if report.partial:
        click.get_current_context().exit(2)


@cli.command(name="impact")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("file_path", metavar="FILE")
@click.option("--depth", type=click.IntRange(min=1), help="Only show importers within this many hops.")
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def import_impact(repo: str, file_path: str, depth: int | None, fmt: str):
    """List direct and indirect importers of FILE, relative to REPO."""
    import json

    file_path = file_path.replace(os.sep, "/")
    graph, report = _scan_import_graph(repo)
    try:
        dependents = graph.impact_of(file_path, max_depth=depth)
    except ValueError as exc:
        raise click.UsageError(str(exc)) from exc

    if fmt == "json":
        payload = {
            "file": file_path,
            "dependents": [{"path": path, "distance": distance} for path, distance in dependents],
            "direct": sum(distance == 1 for _, distance in dependents),
            "total": len(dependents),
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
    elif not dependents:
        click.echo(f"No file in the scanned graph imports {file_path}.")
    else:
        scope = f"within {depth} hop(s)" if depth is not None else "directly or indirectly"
        click.echo(f"{len(dependents)} files import {file_path} {scope}:")
        for path, distance in dependents:
            click.echo(f"  {distance}  {path}")


@cli.command(name="affected-tests")
@click.argument("repo", type=click.Path(exists=True, file_okay=False))
@click.argument("files", nargs=-1, metavar="[FILE]...")
@click.option("--diff", "refspec", metavar="REFSPEC", help="Take changed paths from a git refspec instead of FILE arguments.")
@click.option("--depth", type=click.IntRange(min=1), help="Only consider test importers within this many hops.")
@click.option("--explain", is_flag=True, help="Include one shortest import path from each affected test to the changed file.")
@click.option("--format", "fmt", type=click.Choice(["text", "json"]), default="text", show_default=True)
def affected_tests(
    repo: str, files: tuple[str, ...], refspec: str | None, depth: int | None, explain: bool, fmt: str
):
    """List test files affected through the static import graph.

    Pass repo-relative FILE paths or a git REFSPEC (for example
    main...HEAD) to select changed files. Only resolved imports are followed;
    dynamic imports and test runners that discover tests by convention are
    outside this graph.
    """
    import json

    from repowiki.core.affected import build_affected_report
    from repowiki.core.diff import diff_files

    if _is_url(repo):
        raise click.UsageError("affected-tests works on local directories only, not URLs")
    if files and refspec is not None:
        raise click.UsageError("FILE arguments and --diff are mutually exclusive")
    if not files and refspec is None:
        raise click.UsageError("affected-tests requires FILE arguments or --diff REFSPEC")

    graph, report = _scan_import_graph(repo)
    if refspec is not None:
        try:
            changes = diff_files(repo, refspec)
        except Exception as exc:
            raise click.UsageError(f"cannot diff '{refspec}' in {repo}: {exc}") from exc
    else:
        changes = []
        seen = set()
        for raw in files:
            normalized = raw.replace("\\", "/")
            if normalized.startswith("./"):
                normalized = normalized[2:]
            if normalized in seen:
                continue
            seen.add(normalized)
            changes.append(("M", normalized, ""))

    result = build_affected_report(graph, changes, max_depth=depth, explain=explain)
    if fmt == "json":
        payload = {
            "root": repo,
            "changed": [
                {
                    "path": entry.path,
                    "change": entry.change,
                    **({"old_path": entry.old_path} if entry.old_path else {}),
                    "tests": [
                        {
                            "path": hit.path,
                            "hops": hit.hops,
                            **({"witness": list(hit.witness)} if explain else {}),
                        }
                        for hit in entry.tests
                    ],
                }
                for entry in result.changed
            ],
            "tests": result.tests,
            "unindexed": result.unindexed,
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        click.echo(json.dumps(payload, ensure_ascii=False))
        return

    if not result.changed and not result.unindexed:
        click.echo("No changed paths.")
        return
    for entry in result.changed:
        label = f"{entry.old_path} -> {entry.path}" if entry.old_path else entry.path
        click.echo(f"{label} [{entry.change}]")
        if not entry.tests:
            click.echo("  (no indexed test imports this file)")
        for hit in entry.tests:
            click.echo(f"  {hit.hops}  {hit.path}")
            if explain and hit.witness:
                click.echo(f"      via {' -> '.join(hit.witness)}")
    if result.unindexed:
        click.echo("Not indexed:")
        for path in result.unindexed:
            click.echo(f"  {path}")
    if result.tests:
        click.echo(f"Tests to run ({len(result.tests)}):")
        for path in result.tests:
            click.echo(f"  {path}")
    else:
        click.echo("No indexed test file imports these changes.")
    click.echo(
        "Static import reach only; dynamic imports, fixture auto-loading "
        "and untracked test runners are not included."
    )


@cli.command(name="diff")
@click.argument("path")
@click.argument("refspec")
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "json"]),
    default="text",
    show_default=True,
)
@click.option("--importers", "importer_limit", type=click.IntRange(1, 50), help="Show up to N direct importers per file.")
def diff_map(path: str, refspec: str, fmt: str, importer_limit: int | None):
    """Print a review order for a diff: changed files ranked by importance.

    REFSPEC is anything `git diff` takes: main...HEAD, v1.2..v1.4, or a
    single ref to compare against the worktree. Each changed file gets its
    repo-wide PageRank plus its blast radius (how many files import it),
    so a reviewer starts where the change actually matters. Zero LLM calls.
    """
    import json

    from repowiki.core.diff import build_diff_report
    from repowiki.core.graph import DependencyGraph
    from repowiki.core.models import ProjectContext, ScanReport
    from repowiki.core.scanner import scan_directory

    if _is_url(path):
        raise click.UsageError("diff works on local directories only, not URLs")

    with console.status("[bold cyan]Mapping repository..."):
        report = ScanReport()
        files = scan_directory(path, report=report)
        project = ProjectContext(name=path, root=path, files=files)
        graph = DependencyGraph.build_from_project(project)

    try:
        diff_report = build_diff_report(path, refspec, graph)
    except Exception as exc:
        raise click.UsageError(f"cannot diff '{refspec}' in {path}: {exc}") from exc

    if report.partial:
        err_console.print(f"[yellow]Partial coverage:[/] {report.summary_line()}")

    entries = [
        {
            "path": f.path.replace(os.sep, "/"),
            "change": f.change,
            **({"old_path": f.old_path.replace(os.sep, "/")} if f.old_path else {}),
            "rank": f.rank or None,
            "score": round(f.score, 6),
            "direct_dependents": f.direct_dependents,
            "transitive_dependents": f.transitive_dependents,
        }
        for f in diff_report.files
    ]
    if importer_limit is not None:
        for entry, changed in zip(entries, diff_report.files, strict=True):
            importers = (
                graph.graph.predecessors(changed.path)
                if changed.change != "D" and changed.path in graph.graph
                else ()
            )
            entry["direct_importers"] = sorted(path.replace(os.sep, "/") for path in importers)[:importer_limit]

    if fmt == "json":
        payload = {
            "root": path,
            "refspec": refspec,
            "file_count": len(files),
            "changed": len(entries),
            "entries": entries,
        }
        if report.partial:
            payload["partial_coverage"] = report.summary_line()
        console.print_json(json.dumps(payload))
        return

    table = Table(title=f"Review order: {refspec} in {path} ({len(entries)} changed)")
    table.add_column("#", justify="right", style="dim", width=4)
    table.add_column("Chg", width=3)
    table.add_column("Rank", justify="right", width=6)
    table.add_column("Blast", justify="right", width=6)
    table.add_column("Path")
    if importer_limit is not None:
        table.add_column("Importers")
    for i, e in enumerate(entries):
        rank = f"#{e['rank']}" if e["rank"] else "-"
        blast = (
            str(e["transitive_dependents"])
            if e["transitive_dependents"] > 0
            else ("0" if e["change"] != "D" else "-")
        )
        shown = e["path"] if not e.get("old_path") else f"{e['old_path']} → {e['path']}"
        extra = [Text("\n".join(e["direct_importers"]) or "-")] if importer_limit is not None else []
        table.add_row(str(i + 1), e["change"], rank, blast, shown, *extra)
    console.print(table)
    console.print(
        "[dim]Rank is the repo-wide PageRank position; blast is how many files "
        "import this one transitively. Deleted files sort last. --format json "
        "gives agents the same review order.[/dim]"
    )


@cli.command()
@click.argument("path_or_url")
@click.option("-o", "--output", default=None, help="Output directory (default: ./wiki)")
@click.option(
    "-f",
    "--format",
    "fmt",
    type=click.Choice(["markdown", "json", "html"]),
    default="markdown",
    help="Output format",
)
@click.option("-l", "--lang", default=None, help="Output language (en/zh/ja/ko)")
@click.option("-m", "--model", default=None, help="LLM model name or alias")
@click.option("--open", "open_browser", is_flag=True, help="Open HTML output in browser")
@click.option(
    "--full",
    is_flag=True,
    help="Ignore incremental state and regenerate every page",
)
@click.option(
    "--site",
    is_flag=True,
    help="Also write a GitHub Pages-ready loader (index.html + .nojekyll) on markdown export",
)
def scan(
    path_or_url: str,
    output: str | None,
    fmt: str,
    lang: str | None,
    model: str | None,
    open_browser: bool,
    full: bool,
    site: bool,
):
    """Scan a local directory or GitHub URL and generate wiki documentation."""
    cfg = Config.load()
    if lang:
        cfg.language = lang
    if model:
        cfg.model = resolve_model(model)
        cfg.apply_endpoint_defaults()
    if output:
        cfg.output_dir = output

    with console.status("[bold cyan]Scanning project..."):
        if _is_url(path_or_url):
            from repowiki.ingest.github import ingest_github

            project = ingest_github(
                path_or_url,
                max_file_size=cfg.max_file_size,
                max_files=cfg.max_files,
            )
        else:
            from repowiki.ingest.local import ingest_local

            project = ingest_local(
                path_or_url,
                max_file_size=cfg.max_file_size,
                max_files=cfg.max_files,
            )

    # display scan results
    console.print()
    console.print(f"[bold green]Project:[/] {project.name}")
    console.print(f"[bold green]Files:[/]   {len(project.files)}")
    console.print(f"[bold green]Lines:[/]   {project.total_lines:,}")

    # language breakdown
    lang_counts: dict[str, int] = {}
    for f in project.files:
        lang_counts[f.language] = lang_counts.get(f.language, 0) + 1

    if lang_counts:
        table = Table(title="Languages", show_header=True, header_style="bold")
        table.add_column("Language", style="cyan")
        table.add_column("Files", justify="right")
        for language, count in sorted(lang_counts.items(), key=lambda x: -x[1])[:10]:
            table.add_row(language, str(count))
        console.print(table)

    # file tree (top 30 entries)
    tree_widget = Tree(f"[bold]{project.name}/[/]")
    _build_rich_tree(tree_widget, project.files, max_entries=30)
    console.print(tree_widget)

    # if we have an API key, run the LLM analysis
    if not cfg.api_key:
        console.print()
        console.print(
            "[yellow]No API key configured. Showing scan results only.[/]\n"
            "Set one with: [bold]repowiki config set api_key YOUR_KEY[/]\n"
            "Or set DEEPSEEK_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY env var."
        )
        return

    # phase 2 will add LLM analysis here
    import asyncio

    asyncio.run(_run_analysis(project, cfg, fmt, open_browser, site, full))


async def _run_analysis(
    project, cfg: Config, fmt: str, open_browser: bool, site: bool = False, full: bool = False
):
    """run the full LLM analysis pipeline."""
    from repowiki.core.analyzer import Analyzer
    from repowiki.core.cache import Cache
    from repowiki.llm.client import LLMClient

    llm = LLMClient(model=cfg.model, api_key=cfg.api_key, api_base=cfg.api_base)
    cache = Cache()
    await cache.init()

    analyzer = Analyzer(
        llm=llm,
        cache=cache,
        language=cfg.language,
        concurrency=cfg.concurrency,
        max_tokens=cfg.max_tokens,
    )

    from rich.progress import Progress, SpinnerColumn, TextColumn

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing project...", total=None)

        def on_progress(step: str):
            progress.update(task, description=step)

        wiki_data = await analyzer.analyze(project, on_progress=on_progress)

    # the spinner line is transient, so surface degraded output persistently
    if analyzer.degraded_modules:
        console.print(
            f"[yellow]Warning: {len(analyzer.degraded_modules)} module(s) got placeholder "
            f"docs after LLM failures: {', '.join(analyzer.degraded_modules)}[/]"
        )

    # export
    from repowiki.core.graph import DependencyGraph
    from repowiki.core.wiki_builder import WikiBuilder

    graph = DependencyGraph.build_from_project(project)
    builder = WikiBuilder()
    wiki = builder.build(project, wiki_data, graph)

    output_dir = cfg.output_dir
    if fmt == "markdown":
        from repowiki.export.markdown import export_markdown

        summary = export_markdown(
            wiki,
            output_dir,
            page_inputs=dict(analyzer.cache_keys),
            model=cfg.model,
            language=cfg.language,
            full=full,
        )
        if summary and (summary["kept"] or summary["removed"]):
            console.print(
                f"[dim]Incremental: {len(summary['written'])} pages written, "
                f"{len(summary['kept'])} unchanged, {len(summary['removed'])} removed[/]"
            )
        if site:
            from repowiki.export.site import write_site_loader

            write_site_loader(output_dir, wiki.project_name)
            console.print("[dim]GitHub Pages loader written (index.html + .nojekyll)[/]")
        console.print(f"\n[bold green]Wiki generated:[/] {output_dir}/")
    elif fmt == "json":
        from repowiki.export.json_export import export_json

        out_path = f"{output_dir}/repowiki.json"
        written = export_json(wiki, out_path)
        console.print(f"\n[bold green]Wiki generated:[/] {out_path}")
        if not written:
            console.print("[dim]Incremental: content unchanged, file left as is[/]")
    elif fmt == "html":
        from repowiki.export.html import export_html

        out_path = f"{output_dir}/repowiki.html"
        written = export_html(wiki, out_path)
        console.print(f"\n[bold green]Wiki generated:[/] {out_path}")
        if not written:
            console.print("[dim]Incremental: content unchanged, file left as is[/]")
        if open_browser:
            import webbrowser

            webbrowser.open(f"file://{out_path}")

    # show token usage
    if llm.total_input_tokens or llm.total_output_tokens:
        console.print(
            f"[dim]Tokens used: {llm.total_input_tokens:,} in / "
            f"{llm.total_output_tokens:,} out"
            f"{f' (${llm.total_cost:.4f})' if llm.total_cost else ''}[/]"
        )

    await cache.close()


def _build_rich_tree(tree: Tree, files, max_entries: int = 30):
    """add files to a Rich tree widget, grouped by directory."""
    dirs: dict[str, list] = {}
    for f in files[:max_entries]:
        from pathlib import Path as P

        parts = P(f.path).parts
        if len(parts) == 1:
            icon = "📄" if not f.is_config else "⚙️"
            tree.add(f"{icon} {f.path} [dim]({f.language})[/]")
        else:
            top = parts[0]
            if top not in dirs:
                dirs[top] = tree.add(f"📁 {top}/")
            # just show the filename under the dir
            icon = "📄" if not f.is_config else "⚙️"
            dirs[top].add(f"{icon} {'/'.join(parts[1:])} [dim]({f.language})[/]")

    remaining = len(files) - max_entries
    if remaining > 0:
        tree.add(f"[dim]... and {remaining} more files[/]")


@cli.command()
@click.argument("path_or_url", default=".")
@click.option("-p", "--port", default=8000, help="Port to serve on")
def serve(path_or_url: str, port: int):
    """Start the RepoWiki web interface."""
    try:
        import uvicorn  # noqa: F401
    except ImportError:
        console.print(
            "[red]Web dependencies not installed.[/]\n"
            "Install with: [bold]pip install repowiki[web][/]"
        )
        raise SystemExit(1)

    console.print(f"[bold cyan]Starting RepoWiki server on port {port}...[/]")
    console.print(f"[bold]Open:[/] http://localhost:{port}")

    import os

    import uvicorn

    if path_or_url != ".":
        # The app factory picks this up and preloads the project instead of
        # starting empty — `repowiki serve some/path` used to silently drop it.
        os.environ["REPOWIKI_SERVE_TARGET"] = path_or_url

    uvicorn.run(
        "repowiki.server.app:create_app",
        host="0.0.0.0",
        port=port,
        factory=True,
        log_level="info",
    )


@cli.command(name="cache-clear")
def cache_clear():
    """Wipe cached LLM analysis results (use after a prompt or model change)."""
    import asyncio

    from repowiki.core.cache import Cache

    async def _clear() -> int:
        cache = Cache()
        await cache.init()
        count = await cache.clear()
        await cache.close()
        return count

    count = asyncio.run(_clear())
    console.print(f"Cleared {count} cached analysis entr{'y' if count == 1 else 'ies'}.")


@cli.command()
@click.argument("path_or_url", default=".")
@click.option("-m", "--model", default=None, help="LLM model name or alias")
@click.option("-l", "--lang", default=None, help="Answer language (en/zh/ja/ko)")
def chat(path_or_url: str, model: str | None, lang: str | None):
    """Ask questions about a codebase in the terminal."""
    cfg = Config.load()
    if model:
        cfg.model = resolve_model(model)
        cfg.apply_endpoint_defaults()
    if lang:
        cfg.language = lang

    if not cfg.api_key:
        console.print(
            "[yellow]No API key configured.[/] Chat needs an LLM.\n"
            "Set one with: [bold]repowiki config set api_key YOUR_KEY[/]\n"
            "Or set DEEPSEEK_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY env var."
        )
        return

    console.print("[dim]Indexing repository...[/]")
    if _is_url(path_or_url):
        from repowiki.ingest.github import ingest_github

        project = ingest_github(
            path_or_url, max_file_size=cfg.max_file_size, max_files=cfg.max_files
        )
    else:
        from repowiki.ingest.local import ingest_local

        project = ingest_local(
            path_or_url, max_file_size=cfg.max_file_size, max_files=cfg.max_files
        )

    from repowiki.core.rag import load_or_build_index

    rag, index_cached = load_or_build_index(project)
    if index_cached:
        console.print(f"[dim]Index unchanged, loaded from cache ({len(rag.chunks)} chunks).[/]")
    elif rag.last_build_stats["reused"]:
        console.print(
            f"[dim]Index refreshed incrementally: reused {rag.last_build_stats['reused']} "
            f"unchanged file(s), rebuilt {rag.last_build_stats['rebuilt']}.[/]"
        )
    if not rag.chunks:
        console.print("[yellow]No readable source found to chat about.[/]")
        return

    console.print(
        f"[bold cyan]RepoWiki Chat:[/] {project.name} "
        f"({len(project.files)} files). Remembers this session. Type 'exit' to quit.\n"
    )

    import asyncio

    history: list[dict] = []
    while True:
        try:
            question = console.input("[bold green]?[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit", ":q"}:
            break
        answer, chunks = asyncio.run(_answer_question(question, rag, cfg, history))
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer})
        console.print(f"\n{answer}\n")
        if chunks:
            refs = " · ".join(
                f"{c.file_path}:{c.line_start}-{c.line_end}" for c in chunks
            )
            console.print(f"[dim]Sources: {refs}[/]")


async def _answer_question(
    question: str, rag, cfg: Config, history: list[dict] | None = None
) -> tuple[str, list]:
    """Retrieve relevant code and ask the LLM a single question."""
    from repowiki.core.rag import format_context
    from repowiki.llm.client import LLMClient
    from repowiki.llm.prompts import build_chat_prompt

    chunks = rag.retrieve(question, top_k=5)
    messages = build_chat_prompt(
        question, format_context(chunks), cfg.language, history=history
    )
    llm = LLMClient(model=cfg.model, api_key=cfg.api_key, api_base=cfg.api_base)
    return await llm.complete(messages), chunks


@cli.group("config")
def config_group():
    """Manage RepoWiki configuration."""
    pass


@config_group.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str):
    """Set a config value (e.g., repowiki config set model deepseek)."""
    cfg = Config.load()
    if key == "model":
        value = resolve_model(value)

    if not hasattr(cfg, key):
        console.print(f"[red]Unknown config key: {key}[/]")
        console.print(f"Valid keys: {', '.join(cfg.__dataclass_fields__.keys())}")
        raise SystemExit(1)

    # int fields would otherwise be persisted as strings and break on load
    if cfg.__dataclass_fields__[key].type == "int":
        try:
            value = int(value)
        except ValueError:
            console.print(f"[red]{key} expects an integer, got {value!r}[/]")
            raise SystemExit(1)

    setattr(cfg, key, value)
    cfg.save()
    console.print(f"[green]Set {key} = {value}[/]")


@config_group.command("get")
@click.argument("key")
def config_get(key: str):
    """Get a config value."""
    cfg = Config.load()
    if not hasattr(cfg, key):
        console.print(f"[red]Unknown config key: {key}[/]")
        raise SystemExit(1)
    val = getattr(cfg, key)
    # mask API key
    if key == "api_key" and val:
        val = val[:8] + "..." + val[-4:]
    console.print(f"{key} = {val}")


@config_group.command("list")
def config_list():
    """Show all config values."""
    cfg = Config.load()
    table = Table(title="Configuration", show_header=True, header_style="bold")
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    table.add_column("Source", style="dim")

    for key in cfg.__dataclass_fields__:
        val = getattr(cfg, key)
        if key == "api_key" and val:
            val = val[:8] + "..." + val[-4:]
        source = "default"
        import os

        env_key = f"REPOWIKI_{key.upper()}"
        if os.getenv(env_key):
            source = f"env ({env_key})"
        table.add_row(key, str(val), source)

    console.print(table)
