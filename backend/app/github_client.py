"""GitHub sync — REAL release data.

Releases in ShipOps are real commits fetched from the public GitHub API
for each project's repo. No auth is used (60 requests/hour unauthenticated),
so results are cached in the database and refetched at most every
GITHUB_SYNC_MIN_INTERVAL_SECONDS unless a manual sync is requested.
"""
from datetime import datetime, timezone

import httpx

from .config import GITHUB_SYNC_MIN_INTERVAL_SECONDS
from .httpclient import make_client
from .models import Release

API_BASE = "https://api.github.com"


class GitHubRateLimited(Exception):
    pass


class GitHubError(Exception):
    pass


def fetch_commits(repo: str, per_page: int = 10):
    """Return a list of {sha, message, author, committed_at, url}."""
    url = f"{API_BASE}/repos/{repo}/commits"
    try:
        with make_client(15.0) as client:
            resp = client.get(url, params={"per_page": per_page})
    except httpx.HTTPError as exc:
        raise GitHubError(f"Could not reach GitHub: {exc}") from exc
    if resp.status_code == 403:
        raise GitHubRateLimited("GitHub API rate limit reached — try again later")
    if resp.status_code != 200:
        raise GitHubError(f"GitHub returned HTTP {resp.status_code}")
    commits = []
    for item in resp.json():
        commit = item.get("commit", {})
        date_raw = commit.get("author", {}).get("date")
        committed_at = None
        if date_raw:
            committed_at = datetime.fromisoformat(date_raw.replace("Z", "+00:00"))
        commits.append(
            {
                "sha": item["sha"],
                "message": (commit.get("message") or "").splitlines()[0][:200],
                "author": commit.get("author", {}).get("name"),
                "committed_at": committed_at,
                "url": item.get("html_url"),
            }
        )
    return commits


def sync_releases(db, project: str, repo: str, per_page: int = 10):
    """Fetch commits and upsert them as Release rows. Returns (added, total)."""
    commits = fetch_commits(repo, per_page=per_page)
    added = 0
    now = datetime.now(timezone.utc)
    for item in commits:
        existing = (
            db.query(Release)
            .filter(Release.project == project, Release.commit_sha == item["sha"])
            .first()
        )
        if existing:
            existing.synced_at = now
            continue
        db.add(
            Release(
                project=project,
                repo=repo,
                commit_sha=item["sha"],
                message=item["message"],
                author=item["author"],
                committed_at=item["committed_at"],
                url=item["url"],
                synced_at=now,
            )
        )
        added += 1
    db.commit()
    return added, len(commits)


def needs_sync(db, project: str) -> bool:
    """True when a project has no releases, or the newest sync is stale."""
    latest = (
        db.query(Release)
        .filter(Release.project == project)
        .order_by(Release.synced_at.desc())
        .first()
    )
    if latest is None:
        return True
    synced_at = latest.synced_at
    if synced_at.tzinfo is None:
        synced_at = synced_at.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - synced_at).total_seconds()
    return age > GITHUB_SYNC_MIN_INTERVAL_SECONDS
