"""GitHub sync: real-commit parsing, dedupe, rate-limit handling."""
import pytest

from app.github_client import GitHubError, GitHubRateLimited, fetch_commits, needs_sync, sync_releases
from app.models import Release
import app.github_client as gh


class FakeResp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeHTTPClient:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url, params=None):
        self.calls.append((url, params))
        return self.resp


PAYLOAD = [
    {"sha": "abc123" + "0" * 34,
     "commit": {"message": "Add live demo links\n\nMore detail", "author": {"name": "Monu", "date": "2026-11-29T11:13:18Z"}},
     "html_url": "https://github.com/alfrid420/opsbridge/commit/abc"},
    {"sha": "def456" + "0" * 34,
     "commit": {"message": "Fix thing", "author": {"name": "Monu", "date": "2026-11-28T10:00:00Z"}},
     "html_url": "https://github.com/alfrid420/opsbridge/commit/def"},
]


def test_fetch_commits_parses(monkeypatch):
    monkeypatch.setattr(gh, "make_client", lambda timeout: FakeHTTPClient(FakeResp(200, PAYLOAD)))
    commits = fetch_commits("alfrid420/opsbridge", per_page=2)
    assert len(commits) == 2
    assert commits[0]["sha"].startswith("abc123")
    assert commits[0]["message"] == "Add live demo links"  # first line only
    assert commits[0]["author"] == "Monu"
    assert commits[0]["committed_at"].year == 2026


def test_fetch_commits_rate_limit(monkeypatch):
    monkeypatch.setattr(gh, "make_client", lambda timeout: FakeHTTPClient(FakeResp(403, {})))
    with pytest.raises(GitHubRateLimited):
        fetch_commits("alfrid420/opsbridge")


def test_fetch_commits_other_error(monkeypatch):
    monkeypatch.setattr(gh, "make_client", lambda timeout: FakeHTTPClient(FakeResp(500, {})))
    with pytest.raises(GitHubError):
        fetch_commits("alfrid420/opsbridge")


def test_sync_adds_and_dedupes(session, monkeypatch):
    monkeypatch.setattr(gh, "fetch_commits", lambda repo, per_page=10: [
        {"sha": "a" * 40, "message": "One", "author": "Monu", "committed_at": None, "url": "u1"},
        {"sha": "b" * 40, "message": "Two", "author": "Monu", "committed_at": None, "url": "u2"},
    ])
    added, total = sync_releases(session, "opsbridge", "alfrid420/opsbridge")
    assert (added, total) == (2, 2)
    added, total = sync_releases(session, "opsbridge", "alfrid420/opsbridge")
    assert added == 0  # second sync adds nothing — dedupe by sha
    assert session.query(Release).count() == 2


def test_needs_sync_logic(session):
    assert needs_sync(session, "opsbridge") is True  # nothing synced yet
    session.add(Release(project="opsbridge", repo="alfrid420/opsbridge", commit_sha="x" * 40,
                        message="m", author="a"))
    session.commit()
    assert needs_sync(session, "opsbridge") is False  # just synced
