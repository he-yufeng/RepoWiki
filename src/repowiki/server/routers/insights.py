"""zero-LLM project insights: repo map and diff review order."""

from __future__ import annotations

import os
import subprocess

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from repowiki.server.app import get_projects
from repowiki.server.models import AffectedTestsRequest, DiffRequest

router = APIRouter()


def _project_or_404(project_id: str):
    proj = get_projects().get(project_id)
    if not proj or proj.get("project") is None:
        return None, JSONResponse({"error": "Project not found"}, status_code=404)
    return proj["project"], None


@router.get("/project/{project_id}/map")
def get_repo_map(project_id: str, top: int = 50):
    """files ranked by dependency PageRank, the same analysis `repowiki map` prints."""
    project, err = _project_or_404(project_id)
    if err:
        return err
    if top <= 0:
        return JSONResponse({"error": "top must be greater than zero"}, status_code=400)

    from repowiki.core.graph import DependencyGraph

    ranked = DependencyGraph.build_from_project(project).rank_files()
    entries = [
        {
            "rank": i + 1,
            # scan paths are platform-native; publish canonical forward-slash form
            "path": p.replace(os.sep, "/"),
            "score": round(score, 6),
            "language": next((f.language for f in project.files if f.path == p), "unknown"),
            "lines": next((f.lines for f in project.files if f.path == p), 0),
        }
        for i, (p, score) in enumerate(ranked[:top])
    ]
    return {"root": project.name, "file_count": len(project.files), "entries": entries}


@router.get("/project/{project_id}/hotspots")
def get_hotspots(
    project_id: str,
    limit: int = 20,
    since: str | None = None,
    github_history: bool = False,
):
    """files ranked by churn weighted by direct importers, the same as `repowiki hotspots`."""
    project, err = _project_or_404(project_id)
    if err:
        return err
    if limit < 1 or limit > 100:
        return JSONResponse({"error": "limit must be between 1 and 100"}, status_code=400)

    from repowiki.core.churn import MIN_CHURN_COMMITS
    from repowiki.core.github_history import github_origin
    from repowiki.core.graph import DependencyGraph
    from repowiki.core.hotspots import build_hotspot_report, normalize_since

    since_value = None
    if since is not None:
        try:
            since_value = normalize_since(since)
        except ValueError as exc:
            return JSONResponse({"error": f"invalid since value '{since}': {exc}"}, status_code=400)

    graph = DependencyGraph.build_from_project(project)
    github_repo = github_origin(project.root) if github_history else None
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    report = build_hotspot_report(
        project.root,
        graph,
        limit=limit,
        github_repo=github_repo,
        token=token,
        since=since_value,
    )
    payload = {
        "root": project.name,
        "commits": report.commits,
        "source": report.source,
        "available": report.available,
        "min_commits": MIN_CHURN_COMMITS,
        "entries": [
            {
                "path": entry.path.replace(os.sep, "/"),
                "touches": entry.touches,
                "importers": entry.importers,
                "score": entry.score,
            }
            for entry in report.entries
        ],
    }
    if report.since is not None:
        payload["since"] = report.since
    if report.source == "github":
        payload["queried_files"] = report.queried_files
    return payload


@router.get("/project/{project_id}/owners")
def get_owners(
    project_id: str,
    limit: int = 20,
    per_file: int = 3,
    since: str | None = None,
):
    """Git commit authors per scanned file, the same as `repowiki owners`."""
    project, err = _project_or_404(project_id)
    if err:
        return err
    if limit < 1 or limit > 100:
        return JSONResponse({"error": "limit must be between 1 and 100"}, status_code=400)
    if per_file < 1 or per_file > 10:
        return JSONResponse({"error": "per_file must be between 1 and 10"}, status_code=400)
    since_value = None
    if since is not None:
        from repowiki.core.hotspots import normalize_since

        try:
            since_value = normalize_since(since)
        except ValueError as exc:
            return JSONResponse(
                {"error": f"invalid since value '{since}': {exc}"}, status_code=400
            )

    from repowiki.core.owners import build_owners_report, serialize_owners

    payload = serialize_owners(
        build_owners_report(
            project.root,
            paths=[f.path for f in project.files],
            since=since_value,
            limit=limit,
            per_file=per_file,
        ),
        project.name,
    )
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.post("/project/{project_id}/diff")
def get_diff_review(project_id: str, req: DiffRequest):
    """changed files in review order, the same analysis `repowiki diff` prints."""
    project, err = _project_or_404(project_id)
    if err:
        return err
    refspec = req.refspec.strip()
    if not refspec:
        return JSONResponse({"error": "refspec must not be empty"}, status_code=400)

    from repowiki.core.diff import build_diff_report
    from repowiki.core.graph import DependencyGraph

    graph = DependencyGraph.build_from_project(project)
    try:
        report = build_diff_report(project.root, refspec, graph)
    except Exception as exc:
        detail = f"cannot diff '{refspec}' in {project.name}: {exc}"
        if _is_shallow_clone(project.root):
            detail += (
                ". The cached clone is shallow (depth 1), so only refs in the "
                "shallow history resolve; scan a local full clone to unlock "
                "arbitrary refspecs"
            )
        return JSONResponse({"error": detail}, status_code=400)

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
        for f in report.files
    ]
    return {
        "root": project.name,
        "refspec": refspec,
        "file_count": len(project.files),
        "changed": len(entries),
        "entries": entries,
    }


@router.post("/project/{project_id}/affected-tests")
def get_affected_tests(project_id: str, req: AffectedTestsRequest):
    """tests affected by changed files, the same analysis as `repowiki affected-tests`."""
    project, err = _project_or_404(project_id)
    if err:
        return err
    refspec = (req.refspec or "").strip()
    files = []
    seen = set()
    for raw in req.files:
        normalized = raw.replace("\\", "/").strip()
        if normalized.startswith("./"):
            normalized = normalized[2:]
        if normalized and normalized not in seen:
            seen.add(normalized)
            files.append(normalized)
    if files and refspec:
        return JSONResponse(
            {"error": "files and refspec are mutually exclusive"}, status_code=400
        )
    if not files and not refspec:
        return JSONResponse(
            {"error": "provide files or refspec"}, status_code=400
        )
    if req.depth is not None and req.depth < 1:
        return JSONResponse({"error": "depth must be at least 1"}, status_code=400)

    from repowiki.core.affected import build_affected_report
    from repowiki.core.diff import diff_files
    from repowiki.core.graph import DependencyGraph

    if refspec:
        try:
            changes = diff_files(project.root, refspec)
        except Exception as exc:
            detail = f"cannot diff '{refspec}' in {project.name}: {exc}"
            if _is_shallow_clone(project.root):
                detail += (
                    ". The cached clone is shallow (depth 1), so only refs in the "
                    "shallow history resolve; scan a local full clone to unlock "
                    "arbitrary refspecs"
                )
            return JSONResponse({"error": detail}, status_code=400)
    else:
        changes = [("M", path, "") for path in files]

    graph = DependencyGraph.build_from_project(project)
    report = build_affected_report(
        graph, changes, max_depth=req.depth, explain=req.explain
    )
    return {
        "root": project.name,
        "changed": [
            {
                "path": entry.path,
                "change": entry.change,
                **({"old_path": entry.old_path} if entry.old_path else {}),
                "tests": [
                    {
                        "path": hit.path,
                        "hops": hit.hops,
                        **({"witness": list(hit.witness)} if req.explain else {}),
                    }
                    for hit in entry.tests
                ],
            }
            for entry in report.changed
        ],
        "tests": report.tests,
        "unindexed": report.unindexed,
    }


@router.get("/project/{project_id}/dataflow")
def get_dataflow(project_id: str):
    """class producers and consumers, the same analysis `repowiki dataflow` prints."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.dataflow import build_dataflow_edges, class_flows

    edges = build_dataflow_edges(project, cap=False)
    flows = class_flows(edges)
    return {
        "root": project.name,
        "classes": [
            {
                "class": flow.node,
                "producers": list(flow.producers),
                "consumers": list(flow.consumers),
            }
            for flow in flows
        ],
    }


@router.get("/project/{project_id}/cycles")
def get_import_cycles(project_id: str):
    """circular import groups and one closed path each, the same as `repowiki cycles`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.graph import DependencyGraph

    cycles = DependencyGraph.build_from_project(project).import_cycles()
    return {
        "root": project.name,
        "cycles": [
            {
                "files": [path.replace(os.sep, "/") for path in members],
                "witness": [path.replace(os.sep, "/") for path in witness],
            }
            for members, witness in cycles
        ],
    }


@router.get("/project/{project_id}/testmap")
def get_test_map(project_id: str):
    """test-to-source import map and both gap lists, the same as `repowiki testmap`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.testmap import build_test_map, serialize_test_map

    return serialize_test_map(build_test_map(project), project.name)


@router.get("/project/{project_id}/dead-code")
def get_dead_code(project_id: str):
    """unreferenced top-level Python definitions, the same as `repowiki dead-code`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.deadcode import build_dead_code_report, serialize_dead_code

    return serialize_dead_code(build_dead_code_report(project), project.name)


@router.get("/project/{project_id}/dead-modules")
def get_dead_modules(project_id: str):
    """Python modules with no inbound import edge, the same as `repowiki dead-modules`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.deadmodules import build_dead_module_report, serialize_dead_modules

    return serialize_dead_modules(build_dead_module_report(project), project.name)


@router.get("/project/{project_id}/unused-imports")
def get_unused_imports(project_id: str):
    """unused Python import bindings, the same as `repowiki unused-imports`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.unusedimports import build_unused_import_report, serialize_unused_imports

    return serialize_unused_imports(build_unused_import_report(project), project.name)


@router.get("/project/{project_id}/exports")
def get_exports(project_id: str):
    """undefined names in literal Python __all__ lists, the same as `repowiki check-exports`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.exports import build_check_exports_report, serialize_exports

    return serialize_exports(build_check_exports_report(project), project.name)


@router.get("/project/{project_id}/unused-deps")
def get_unused_deps(project_id: str, include_dev: bool = False):
    """Declared dependencies whose imports never appear in scanned source."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.unuseddeps import build_unused_deps_report, serialize_unused_deps

    report = build_unused_deps_report(project, include_dev=include_dev)
    payload = serialize_unused_deps(report, project.name, include_dev=include_dev)
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.get("/project/{project_id}/env-vars")
def get_env_vars(project_id: str):
    """Literal environment-variable reads, the same as `repowiki env-vars`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.envvars import build_env_vars_report, serialize_env_vars

    report = build_env_vars_report(project)
    payload = serialize_env_vars(report, project.name)
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.get("/project/{project_id}/relative-imports")
def get_relative_imports(project_id: str):
    """unresolved explicit Python relative imports, the same as `repowiki relative-imports`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.relative_imports import (
        build_relative_import_report,
        serialize_relative_imports,
    )

    return serialize_relative_imports(build_relative_import_report(project), project.name)


@router.get("/project/{project_id}/inheritance")
def get_inheritance(project_id: str):
    """Python class inheritance from local bases, the same as `repowiki inheritance`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.inheritance import build_inheritance_report, serialize_inheritance

    return serialize_inheritance(build_inheritance_report(project), project.name)


@router.get("/project/{project_id}/complexity")
def get_complexity(project_id: str):
    """Python function complexity, the same as `repowiki complexity`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.complexity import build_complexity_report, serialize_complexity

    payload = serialize_complexity(build_complexity_report(project), project.name)
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.get("/project/{project_id}/docstrings")
def get_docstrings(project_id: str):
    """Python docstring coverage, the same as `repowiki docstrings`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.docstrings import build_docstring_report, serialize_docstrings

    report = build_docstring_report(project)
    payload = serialize_docstrings(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/annotations")
def get_annotations(project_id: str):
    """Python type-annotation coverage, the same as `repowiki annotations`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.annotations import build_annotation_report, serialize_annotations

    report = build_annotation_report(project)
    payload = serialize_annotations(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/todos")
def get_todos(project_id: str):
    """Python TODO/FIXME comment audit, the same as `repowiki todos`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.todos import build_todo_report, serialize_todos

    report = build_todo_report(project)
    payload = serialize_todos(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/exceptions")
def get_exceptions(project_id: str):
    """Python exception handler audit, the same as `repowiki exceptions`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.exceptions import build_exception_report, serialize_exceptions

    report = build_exception_report(project)
    payload = serialize_exceptions(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/debuggers")
def get_debuggers(project_id: str):
    """Static debugger entry-point audit, the same as `repowiki debuggers`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.debuggers import build_debugger_report, serialize_debuggers

    report = build_debugger_report(project)
    payload = serialize_debuggers(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/mutable-defaults")
def get_mutable_defaults(project_id: str):
    """Static mutable-default-argument audit, the same as `repowiki mutable-defaults`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.mutable_defaults import (
        build_mutable_defaults_report,
        serialize_mutable_defaults,
    )

    report = build_mutable_defaults_report(project)
    payload = serialize_mutable_defaults(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/unsafe-calls")
def get_unsafe_calls(project_id: str):
    """Static unsafe-call audit, the same as `repowiki unsafe-calls`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.unsafe_calls import build_unsafe_call_report, serialize_unsafe_calls

    report = build_unsafe_call_report(project)
    payload = serialize_unsafe_calls(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/weak-hashes")
def get_weak_hashes(project_id: str):
    """Static weak-hash audit, the same as `repowiki weak-hashes`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.weak_hashes import build_weak_hash_report, serialize_weak_hashes

    report = build_weak_hash_report(project)
    payload = serialize_weak_hashes(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/identity-comparisons")
def get_identity_comparisons(project_id: str):
    """Static identity-comparison audit, the same as `repowiki identity-comparisons`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.identity_comparisons import (
        build_identity_comparison_report,
        serialize_identity_comparisons,
    )

    report = build_identity_comparison_report(project)
    payload = serialize_identity_comparisons(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/blocking-calls")
def get_blocking_calls(project_id: str):
    """Static blocking-call audit, the same as `repowiki blocking-calls`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.blocking_calls import (
        build_blocking_call_report,
        serialize_blocking_calls,
    )

    report = build_blocking_call_report(project)
    payload = serialize_blocking_calls(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/call-cycles")
def get_call_cycles(project_id: str):
    """Static call-cycle report, the same as `repowiki call-cycles`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.call_cycles import build_call_cycle_report, serialize_call_cycles

    report = build_call_cycle_report(project)
    payload = serialize_call_cycles(report, project.name)
    partial = []
    if project.coverage is not None and project.coverage.partial:
        partial.append(project.coverage.summary_line())
    if report.parse_errors:
        partial.append(f"{len(report.parse_errors)} Python file(s) could not be parsed")
    if partial:
        payload["partial_coverage"] = "; ".join(partial)
    return payload


@router.get("/project/{project_id}/secrets")
def get_secrets(project_id: str):
    """Static hardcoded-secret pattern audit, the same as `repowiki secrets`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.secret_audit import build_secret_report, serialize_secrets

    payload = serialize_secrets(build_secret_report(project), project.name)
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.get("/project/{project_id}/duplicates")
def get_duplicates(project_id: str):
    """Cross-file duplicate Python function bodies, the same as `repowiki duplicates`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.duplicates import build_duplicate_report, serialize_duplicates

    payload = serialize_duplicates(build_duplicate_report(project), project.name)
    if project.coverage is not None and project.coverage.partial:
        payload["partial_coverage"] = project.coverage.summary_line()
    return payload


@router.get("/project/{project_id}/coupling")
def get_coupling(project_id: str):
    """Module afferent/efferent coupling, the same as `repowiki coupling`."""
    project, err = _project_or_404(project_id)
    if err:
        return err

    from repowiki.core.coupling import build_coupling_report, serialize_coupling
    from repowiki.core.graph import DependencyGraph

    graph = DependencyGraph.build_from_project(project)
    payload = serialize_coupling(build_coupling_report(project.root, graph))
    payload["root"] = project.name
    return payload


def _is_shallow_clone(root: str) -> bool:
    try:
        out = subprocess.run(
            ["git", "-C", root, "rev-parse", "--is-shallow-repository"],
            capture_output=True,
            timeout=5,
        )
        return out.stdout.decode().strip() == "true"
    except Exception:
        return False
