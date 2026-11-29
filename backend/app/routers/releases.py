"""Releases — real GitHub commits, synced on demand."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..github_client import GitHubError, GitHubRateLimited, needs_sync, sync_releases
from ..models import Release, Service, User
from ..schemas import ReleaseOut
from ..security import get_current_user, require_role
from ..serializers import release_out

router = APIRouter(prefix="/api", tags=["releases"])


@router.get("/releases", response_model=list[ReleaseOut])
def list_releases(project: str | None = None, limit: int = 20,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Release).order_by(Release.committed_at.desc().nullslast(), Release.id.desc())
    if project:
        query = query.filter(Release.project == project)
    return [release_out(r) for r in query.limit(min(limit, 50)).all()]


class SyncRequest(BaseModel):
    project: str


@router.post("/releases/sync")
def sync_project(body: SyncRequest, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin", "operator"))):
    """Fetch the latest real commits from GitHub for one project."""
    service = (
        db.query(Service)
        .filter(Service.project == body.project, Service.repo.isnot(None))
        .first()
    )
    if not service:
        raise HTTPException(status_code=404, detail="No repo known for that project")
    try:
        added, total = sync_releases(db, body.project, service.repo)
    except GitHubRateLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc))
    except GitHubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"project": body.project, "added": added, "fetched": total}


@router.get("/releases/needs-sync")
def sync_status(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Which projects are due a GitHub sync (stale or never synced)."""
    projects = sorted({s.project for s in db.query(Service).filter(Service.repo.isnot(None)).all()})
    return {p: needs_sync(db, p) for p in projects}
