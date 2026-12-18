"""bounded GitHub commit counts for shallow clones.

`file_churn` reads local git history; a repo scanned from a URL is cached as a
depth-1 clone, so it sees one commit and the hotspot ranking stays
unavailable. This module asks the origin's GitHub API for a per-file commit
count, one request per selected file, with a hard request cap and no LLM
calls.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

log = logging.getLogger(__name__)

MAX_GITHUB_FILES = 10  # one commits request per file; hard cap per ranking
_REQUEST_TIMEOUT = 10  # seconds per request
_LAST_PAGE_RE = re.compile(r'[?&]page=(\d+)>;\s*rel="last"')
_GITHUB_REMOTE_RE = re.compile(r"(?:^|[/@:])github\.com[:/]([^/\s]+)/([^/\s#?]+)")


def github_origin(root: str) -> tuple[str, str] | None:
    """Return (owner, repo) when the checkout's origin is a GitHub remote."""
    try:
        result = subprocess.run(
            ["git", "-C", root, "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    match = _GITHUB_REMOTE_RE.search(result.stdout.strip().rstrip("/"))
    if not match:
        return None
    owner, repo = match.group(1), match.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo:
        return None
    return owner, repo


def file_commit_counts(
    owner: str,
    repo: str,
    paths: list[str],
    *,
    since: str | None = None,
    token: str | None = None,
    timeout: float = _REQUEST_TIMEOUT,
    opener=urlopen,
) -> dict[str, int] | None:
    """Commit count per path from the GitHub commits API, or None on failure.

    Each file costs one request: `per_page=1` plus the last page in the Link
    header gives the total without paging. Any failed request returns None so
    a partial count never turns into a ranking. The token, when present, goes
    into the request header only and is never logged. `since` narrows the
    count to commits at or after that ISO 8601 UTC timestamp.
    """
    counts: dict[str, int] = {}
    for path in paths:
        url = (
            f"https://api.github.com/repos/{owner}/{repo}/commits"
            f"?path={quote(path, safe='')}&per_page=1"
        )
        if since is not None:
            url += f"&since={quote(since, safe='')}"
        request = Request(url, headers={"Accept": "application/vnd.github+json"})
        request.add_header("User-Agent", "repowiki")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with opener(request, timeout=timeout) as response:
                payload = json.loads(response.read())
                link = response.headers.get("Link", "")
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            log.debug("GitHub commits request failed for %s: %s", path, error)
            return None
        match = _LAST_PAGE_RE.search(link)
        if match:
            counts[path] = int(match.group(1))
        else:
            counts[path] = len(payload) if isinstance(payload, list) else 0
    return counts
