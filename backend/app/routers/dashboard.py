"""Dashboard, projects overview, public stats, audit log."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..healthcheck import service_stats
from ..models import AuditLog, Deployment, Incident, Release, Service, User
from ..security import get_current_user, require_role
from ..serializers import check_out, deployment_out, incident_out, release_out, service_out

router = APIRouter(prefix="/api", tags=["dashboard"])


def _overall_status(db):
    live = db.query(Service).filter(Service.status == "live").all()
    if not live:
        return "unknown"
    degraded = False
    any_check = False
    for service in live:
        stats = service_stats(db, service)
        last = stats["last_check"]
        if last is None:
            continue
        any_check = True
        if not last.ok:
            return "down"
        # Currently up, but had failures in the last 24h.
        if stats["uptime_pct"] is not None and stats["uptime_pct"] < 100:
            degraded = True
    if not any_check:
        return "unknown"  # no checks have run yet — do not claim healthy
    return "degraded" if degraded else "healthy"


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    services = db.query(Service).order_by(Service.id).all()
    live = [s for s in services if s.status == "live"]
    healthy = 0
    uptimes = []
    for service in live:
        stats = service_stats(db, service)
        if stats["last_check"] and stats["last_check"].ok:
            healthy += 1
        if stats["uptime_pct"] is not None:
            uptimes.append(stats["uptime_pct"])
    deployments = (
        db.query(Deployment).order_by(Deployment.started_at.desc(), Deployment.id.desc()).limit(5).all()
    )
    incidents = (
        db.query(Incident).filter(Incident.resolved_at.is_(None))
        .order_by(Incident.started_at.desc()).all()
    )
    releases = (
        db.query(Release).order_by(Release.committed_at.desc().nullslast(), Release.id.desc()).limit(5).all()
    )
    return {
        "overall_status": _overall_status(db),
        "services_total": len(services),
        "services_live": len(live),
        "services_healthy": healthy,
        "avg_uptime_24h": round(sum(uptimes) / len(uptimes), 1) if uptimes else None,
        "open_incidents": len(incidents),
        "services": [service_out(db, s) for s in services],
        "recent_deployments": [deployment_out(db, d) for d in deployments],
        "open_incident_list": [incident_out(db, i) for i in incidents],
        "recent_releases": [release_out(r) for r in releases],
    }


@router.get("/projects")
def projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Per-project view: status, current release, services, releases."""
    services = db.query(Service).order_by(Service.id).all()
    projects = {}
    for service in services:
        projects.setdefault(service.project, {"services": [], "repo": service.repo})
        projects[service.project]["services"].append(service)
    result = []
    for project, data in sorted(projects.items()):
        live = [s for s in data["services"] if s.status == "live"]
        status = "live" if live else data["services"][0].status
        current_dep = (
            db.query(Deployment)
            .filter(Deployment.project == project, Deployment.current.is_(True),
                    Deployment.status == "succeeded")
            .order_by(Deployment.id.desc())
            .first()
        )
        if current_dep:
            current_sha, source = current_dep.release.commit_sha[:7], "deployment"
        else:
            latest = (
                db.query(Release).filter(Release.project == project)
                .order_by(Release.committed_at.desc().nullslast(), Release.id.desc())
                .first()
            )
            # No deployment has run yet: Render/Vercel auto-deploy on push,
            # so the latest main commit is ASSUMED live — labelled as such.
            current_sha = latest.commit_sha[:7] if latest else None
            source = "auto-deploy-assumption" if latest else "none"
        releases = (
            db.query(Release).filter(Release.project == project)
            .order_by(Release.committed_at.desc().nullslast(), Release.id.desc())
            .limit(10)
            .all()
        )
        result.append({
            "project": project,
            "repo": data["repo"],
            "status": status,
            "current_sha": current_sha,
            "current_source": source,
            "services": [service_out(db, s) for s in data["services"]],
            "releases": [release_out(r) for r in releases],
        })
    return result


@router.get("/public/stats")
def public_stats(db: Session = Depends(get_db)):
    """Unauthenticated counts only — used by the landing-page stats strip."""
    services = db.query(Service).all()
    live = [s for s in services if s.status == "live"]
    healthy = 0
    uptimes = []
    for service in live:
        from ..healthcheck import service_stats as _stats
        stats = _stats(db, service)
        if stats["last_check"] and stats["last_check"].ok:
            healthy += 1
        if stats["uptime_pct"] is not None:
            uptimes.append(stats["uptime_pct"])
    deployments = db.query(Deployment).count()
    succeeded = db.query(Deployment).filter(Deployment.status == "succeeded").count()
    open_incidents = db.query(Incident).filter(Incident.resolved_at.is_(None)).count()
    return {
        "services_total": len(services),
        "services_live": len(live),
        "services_healthy": healthy,
        "avg_uptime_24h": round(sum(uptimes) / len(uptimes), 1) if uptimes else None,
        "deployments_total": deployments,
        "deployments_succeeded": succeeded,
        "open_incidents": open_incidents,
        "overall_status": _overall_status(db),
    }


@router.get("/audit")
def audit_log(limit: int = 50, db: Session = Depends(get_db),
              user: User = Depends(require_role("admin", "operator"))):
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 100)).all()
    out = []
    for row in rows:
        actor = db.query(User).filter(User.id == row.actor_id).first() if row.actor_id else None
        out.append({
            "id": row.id,
            "actor_email": actor.email if actor else None,
            "action": row.action,
            "target": row.target,
            "detail": row.detail,
            "created_at": row.created_at,
        })
    return out
