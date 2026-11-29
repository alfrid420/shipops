"""Deployments — SIMULATED pipelines (see pipeline.py).

Creating a deployment never touches the real host. It records a
simulated pipeline run whose only real step is the verify stage
(a genuine HTTP health check). Rollback redeploys a previous release
the same way.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Deployment, Release, Service, User
from ..pipeline import run_deployment
from ..schemas import DeployRequest, DeploymentOut, RollbackRequest
from ..security import get_current_user, require_role
from ..serializers import deployment_out

router = APIRouter(prefix="/api", tags=["deployments"])


def _current_release(db, project: str):
    """The release currently marked live for a project, or None."""
    dep = (
        db.query(Deployment)
        .filter(Deployment.project == project, Deployment.current.is_(True),
                Deployment.status == "succeeded")
        .order_by(Deployment.id.desc())
        .first()
    )
    return dep.release if dep else None


def _running_deployment(db, project: str):
    return (
        db.query(Deployment)
        .filter(Deployment.project == project, Deployment.status == "running")
        .first()
    )


@router.get("/deployments", response_model=list[DeploymentOut])
def list_deployments(project: str | None = None, limit: int = 20,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(Deployment).order_by(Deployment.started_at.desc(), Deployment.id.desc())
    if project:
        query = query.filter(Deployment.project == project)
    return [deployment_out(db, d) for d in query.limit(min(limit, 50)).all()]


@router.get("/deployments/{deployment_id}", response_model=DeploymentOut)
def get_deployment(deployment_id: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    dep = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not dep:
        raise HTTPException(status_code=404, detail="Deployment not found")
    return deployment_out(db, dep, with_logs=True)


@router.post("/deployments", response_model=DeploymentOut, status_code=202)
def create_deployment(body: DeployRequest, background: BackgroundTasks,
                      db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
    release = db.query(Release).filter(Release.id == body.release_id).first()
    if not release:
        raise HTTPException(status_code=404, detail="Release not found — sync releases from GitHub first")
    live = db.query(Service).filter(Service.project == release.project, Service.status == "live").all()
    if not live:
        raise HTTPException(
            status_code=400,
            detail=f"{release.project} is not live yet — it is a slot, not a deployment target",
        )
    if _running_deployment(db, release.project):
        raise HTTPException(status_code=409, detail="Another deployment is already running for this project")
    dep = Deployment(
        project=release.project, release_id=release.id, kind="deploy",
        mode="simulated", status="running", actor_id=user.id, break_verify=body.break_verify,
    )
    db.add(dep)
    db.commit()
    db.refresh(dep)
    background.add_task(run_deployment, dep.id)
    return deployment_out(db, dep)


@router.post("/deployments/{deployment_id}/rollback", response_model=DeploymentOut, status_code=202)
def rollback_deployment(deployment_id: int, body: RollbackRequest, background: BackgroundTasks,
                        db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
    source = db.query(Deployment).filter(Deployment.id == deployment_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Deployment not found")
    target = db.query(Release).filter(Release.id == body.release_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target release not found")
    if target.project != source.project:
        raise HTTPException(status_code=400, detail="Target release belongs to a different project")
    current = _current_release(db, source.project)
    if current and target.commit_sha == current.commit_sha:
        raise HTTPException(status_code=400, detail="That release is already the current live one")
    if (current and target.committed_at and current.committed_at
            and target.committed_at >= current.committed_at):
        raise HTTPException(status_code=400, detail="Rollback target must be older than the current release")
    if _running_deployment(db, source.project):
        raise HTTPException(status_code=409, detail="Another deployment is already running for this project")
    dep = Deployment(
        project=source.project, release_id=target.id, kind="rollback",
        mode="simulated", status="running", actor_id=user.id,
    )
    db.add(dep)
    db.commit()
    db.refresh(dep)
    background.add_task(run_deployment, dep.id)
    return deployment_out(db, dep)
