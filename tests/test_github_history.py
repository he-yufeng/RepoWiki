"""bounded GitHub commit counts for shallow clones."""

import json
from urllib.error import HTTPError

from repowiki.core.github_history import file_commit_counts


class FakeResponse:
    def __init__(self, payload, headers=None):
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _opener(payload, headers=None, captured=None):
    def open_url(request, timeout=None):
        if captured is not None:
            captured.append((request, timeout))
        return FakeResponse(payload, headers)

    return open_url


def test_counts_use_the_last_link_page():
    headers = {
        "Link": '<https://api.github.com/repositories/1/commits?path=a.py&per_page=1&page=2>; rel="next", '
        '<https://api.github.com/repositories/1/commits?path=a.py&per_page=1&page=57>; rel="last"'
    }
    captured = []

    counts = file_commit_counts(
        "acme", "repo", ["src/app.py"], opener=_opener([{"sha": "x"}], headers, captured)
    )

    assert counts == {"src/app.py": 57}
    request, timeout = captured[0]
    assert request.full_url == (
        "https://api.github.com/repos/acme/repo/commits?path=src%2Fapp.py&per_page=1"
    )
    assert timeout == 10


def test_counts_use_the_items_without_a_link_header():
    counts = file_commit_counts("acme", "repo", ["a.py"], opener=_opener([{"sha": "x"}]))

    assert counts == {"a.py": 1}


def test_an_empty_file_counts_zero():
    counts = file_commit_counts("acme", "repo", ["a.py"], opener=_opener([]))

    assert counts == {"a.py": 0}


def test_the_token_is_sent_when_present():
    captured = []

    file_commit_counts(
        "acme", "repo", ["a.py"], token="secret", opener=_opener([{"sha": "x"}], captured=captured)
    )

    request, _ = captured[0]
    assert request.headers.get("Authorization") == "Bearer secret"


def test_since_is_added_to_the_commits_query():
    captured = []

    counts = file_commit_counts(
        "acme", "repo", ["src/app.py"], since="2026-12-01T00:00:00Z",
        opener=_opener([{"sha": "x"}], {"Link": '<https://api.github.com/x?page=4>; rel="last"'}, captured),
    )

    assert counts == {"src/app.py": 4}
    request, _ = captured[0]
    assert request.full_url == (
        "https://api.github.com/repos/acme/repo/commits"
        "?path=src%2Fapp.py&per_page=1&since=2026-12-01T00%3A00%3A00Z"
    )


def test_a_failed_request_returns_none():
    def fail(request, timeout=None):
        raise HTTPError(request.full_url, 403, "rate limited", {}, None)

    assert file_commit_counts("acme", "repo", ["a.py"], opener=fail) is None


def test_no_paths_makes_no_request():
    def fail(*args, **kwargs):
        raise AssertionError("no request expected")

    assert file_commit_counts("acme", "repo", [], opener=fail) == {}
