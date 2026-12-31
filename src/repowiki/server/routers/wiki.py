"""wiki content endpoints."""

from __future__ import annotations

import os

from fastapi import APIRouter

from repowiki.server.app import get_projects

router = APIRouter()


@router.get("/project/{project_id}/wiki")
async def get_wiki(project_id: str):
    """get the full wiki structure (sidebar + page list)."""
    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("wiki"):
        return {"error": "Wiki not ready"}

    wiki = proj["wiki"]
    return {
        "project_name": wiki.project_name,
        "sidebar": _serialize_sidebar(wiki.sidebar),
        "pages": [
            {"id": p.id, "title": p.title, "order": p.order, "parent_id": p.parent_id}
            for p in wiki.pages
        ],
    }


@router.get("/project/{project_id}/wiki/{page_id:path}")
async def get_page(project_id: str, page_id: str):
    """get a single wiki page content."""
    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("wiki"):
        return {"error": "Wiki not ready"}

    page = proj["wiki"].get_page(page_id)
    if not page:
        return {"error": f"Page '{page_id}' not found"}

    return {
        "id": page.id,
        "title": page.title,
        "content": page.content,
    }


@router.get("/project/{project_id}/file/{file_path:path}")
async def get_file(project_id: str, file_path: str):
    """get file content with language detection."""
    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("project"):
        return {"error": "Project not ready"}

    project = proj["project"]
    for f in project.files:
        if f.path == file_path:
            return {
                "path": f.path,
                "language": f.language,
                "content": f.content or f.preview,
                "lines": f.lines,
            }

    return {"error": f"File '{file_path}' not found"}


@router.get("/project/{project_id}/symbols")
async def get_symbols(project_id: str):
    """get the structured symbol index (same data the index page renders)."""
    import dataclasses

    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("wiki"):
        return {"error": "Wiki not ready"}

    wiki = proj["wiki"]
    return {
        "project_name": wiki.project_name,
        "symbols": [dataclasses.asdict(symbol) for symbol in getattr(wiki, "symbols", [])],
    }


@router.get("/project/{project_id}/calls")
async def get_call_relations(project_id: str, symbol: str):
    """get direct static callers and callees for one indexed Python symbol."""
    from repowiki.core.callgraph import build_call_graph, match_call_nodes

    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("project"):
        return {"error": "Project not ready"}

    edges, nodes = build_call_graph(proj["project"], cap=False)
    matches = match_call_nodes(nodes, symbol.replace("\\", "/"))
    if not matches:
        return {"error": f"Symbol not found in the scanned Python call graph: {symbol}"}
    if len(matches) > 1:
        return {
            "error": "Symbol is ambiguous; use a qualified node",
            "candidates": sorted(matches),
        }
    selected = matches[0]
    return {
        "symbol": selected,
        "callers": sorted(source for source, targets in edges.items() if selected in targets),
        "callees": sorted(edges.get(selected, set())),
    }


@router.get("/project/{project_id}/cards")
def get_cards(project_id: str, github_history: bool = False):
    """get the structured knowledge cards (same data the cards page renders).

    When local history is too thin for churn hotspots, `github_history=true`
    fills them from the origin's GitHub commit counts through the same bounded
    per-file request cap as `repowiki hotspots --github-history`.
    """
    import dataclasses

    from repowiki.core.churn import MIN_CHURN_COMMITS, file_churn

    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("wiki"):
        return {"error": "Wiki not ready"}

    wiki = proj["wiki"]
    project = proj.get("project")
    cards = [dataclasses.asdict(card) for card in getattr(wiki, "cards", [])]
    commits = file_churn(project.root)[1] if project is not None else 0
    source: str | None = "local" if commits >= MIN_CHURN_COMMITS else None
    github_available = False
    queried_files: int | None = None
    if project is not None and commits < MIN_CHURN_COMMITS:
        from repowiki.core.github_history import github_origin

        github_repo = github_origin(project.root)
        github_available = github_repo is not None
        if github_history and github_repo is not None:
            from repowiki.core.graph import DependencyGraph
            from repowiki.core.hotspots import github_card_hotspots

            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
            fill = github_card_hotspots(
                DependencyGraph.build_from_project(project),
                [card["name"] for card in cards],
                github_repo,
                token=token,
            )
            if fill is not None and fill.queried_files > 0:
                for card in cards:
                    card["hotspots"] = fill.hotspots.get(card["name"], [])
                source = "github"
                queried_files = fill.queried_files
    hotspots_meta = {
        "source": source,
        "commits": commits,
        "available": source is not None,
        "min_commits": MIN_CHURN_COMMITS,
        "github_history_available": github_available,
    }
    if queried_files is not None:
        hotspots_meta["queried_files"] = queried_files
    return {
        "project_name": wiki.project_name,
        "cards": cards,
        "hotspots": hotspots_meta,
    }


@router.get("/project/{project_id}/graph")
async def get_graph(project_id: str):
    """get the dependency graph as nodes + edges."""
    projects = get_projects()
    proj = projects.get(project_id)
    if not proj or not proj.get("project"):
        return {"error": "Project not ready"}

    from repowiki.core.graph import DependencyGraph
    graph = DependencyGraph.build_from_project(proj["project"])

    nodes = [
        {"id": n, **graph.graph.nodes[n]}
        for n in graph.graph.nodes
    ]
    edges = [
        {"source": s, "target": t}
        for s, t in graph.graph.edges
    ]
    rankings = [
        {"path": path, "score": round(score, 6)}
        for path, score in graph.rank_files()[:20]
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "rankings": rankings,
        "mermaid": graph.to_mermaid(),
    }


def _serialize_sidebar(items) -> list[dict]:
    result = []
    for item in items:
        entry = {"title": item.title, "page_id": item.page_id}
        if item.children:
            entry["children"] = _serialize_sidebar(item.children)
        result.append(entry)
    return result
