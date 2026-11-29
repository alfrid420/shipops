"""Services + health checks + incidents."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..healthcheck import perform_check
from ..models import AuditLog, HealthCheck, Incident, Service, User
from ..schemas import IncidentOut, ServiceCreate, ServiceOut
from ..security import get_current_user, require_role
from ..serializers import check_out, incident_out, service_out

router = APIRouter(prefix="/api", tags=["services"])


@router.get("/services", response_model=list[ServiceOut])
def list_services(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    services = db.query(Service).order_by(Service.id).all()
    return [service_out(db, s) for s in services]


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    return service_out(db, service)


@router.get("/services/{service_id}/checks")
def service_checks(service_id: int, limit: int = 20, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    rows = (
        db.query(HealthCheck)
        .filter(HealthCheck.service_id == service_id)
        .order_by(HealthCheck.id.desc())
        .limit(min(limit, 100))
        .all()
    )
    return [check_out(r) for r in rows]


@router.post("/services", response_model=ServiceOut, status_code=201)
def create_service(body: ServiceCreate, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin"))):
    if not (body.live_url.startswith("http://") or body.live_url.startswith("https://")):
        raise HTTPException(status_code=422, detail="live_url must start with http:// or https://")
    service = Service(
        name=body.name, project=body.project, kind=body.kind, repo=body.repo,
        live_url=body.live_url, health_url=body.health_url, status=body.status,
    )
    db.add(service)
    db.commit()
    db.refresh(service)
    db.add(AuditLog(actor_id=user.id, action="service created", target=service.name,
                    detail=f"{service.kind} {service.live_url}"))
    db.commit()
    return service_out(db, service)


class CheckNowResponse(BaseModel):
    check: dict


@router.post("/services/{service_id}/check-now")
def check_now(service_id: int, db: Session = Depends(get_db),
              user: User = Depends(require_role("admin", "operator"))):
    """Run a REAL health check right now and store the result."""
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    if service.status != "live":
        raise HTTPException(status_code=400, detail="Service is not live yet — nothing to check")
    check = perform_check(db, service)
    return {"check": check_out(check)}


class SimulateRequest(BaseModel):
    simulate_down: bool


@router.post("/services/{service_id}/simulate")
def set_simulate(service_id: int, body: SimulateRequest, db: Session = Depends(get_db),
                 user: User = Depends(require_role("admin", "operator"))):
    """Demo control: make health checks record a SIMULATED failure.

    The real service is never touched while this is on. Labelled
    everywhere it appears.
    """
    service = db.query(Service).filter(Service.id == service_id).first()
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    if service.status != "live":
        raise HTTPException(status_code=400, detail="Service is not live yet")
    service.simulate_down = body.simulate_down
    db.add(AuditLog(
        actor_id=user.id,
        action="simulate-down on" if body.simulate_down else "simulate-down off",
        target=service.name,
        detail="Simulated outage toggle — the real service is not affected.",
    ))
    db.commit()
    return service_out(db, service)


@router.get("/incidents", response_model=list[IncidentOut])
def list_incidents(open_only: bool = False, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    query = db.query(Incident).order_by(Incident.started_at.desc())
    if open_only:
        query = query.filter(Incident.resolved_at.is_(None))
    return [incident_out(db, i) for i in query.limit(50).all()]


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(incident_id: int, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "operator"))):
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    if incident.resolved_at is not None:
        raise HTTPException(status_code=400, detail="Incident is already resolved")
    incident.resolved_at = datetime.now(timezone.utc)
    incident.resolved_by = "manual"
    db.add(AuditLog(actor_id=user.id, action="incident resolved (manual)",
                    target=f"incident #{incident.id}", detail=incident.note))
    db.commit()
    return incident_out(db, incident)
