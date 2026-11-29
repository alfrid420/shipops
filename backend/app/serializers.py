"""Serializers: ORM rows -> API dicts (adds computed fields)."""
from .healthcheck import service_stats


def user_out(user):
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


def check_out(check):
    if check is None:
        return None
    return {
        "id": check.id,
        "service_id": check.service_id,
        "checked_at": check.checked_at,
        "status_code": check.status_code,
        "latency_ms": check.latency_ms,
        "ok": check.ok,
        "error": check.error,
        "simulated": check.simulated,
    }


def service_out(db, service):
    stats = service_stats(db, service)
    return {
        "id": service.id,
        "name": service.name,
        "project": service.project,
        "kind": service.kind,
        "repo": service.repo,
        "live_url": service.live_url,
        "health_url": service.health_url,
        "environment": service.environment,
        "status": service.status,
        "simulate_down": service.simulate_down,
        "uptime_pct": stats["uptime_pct"],
        "p50_ms": stats["p50_ms"],
        "p95_ms": stats["p95_ms"],
        "checks_24h": stats["checks"],
        "last_check": check_out(stats["last_check"]),
        "consecutive_failures": stats["consecutive_failures"],
    }


def incident_out(db, incident):
    from .models import Service

    service = db.query(Service).filter(Service.id == incident.service_id).first()
    return {
        "id": incident.id,
        "service_id": incident.service_id,
        "service_name": service.name if service else None,
        "started_at": incident.started_at,
        "resolved_at": incident.resolved_at,
        "kind": incident.kind,
        "failure_count": incident.failure_count,
        "resolved_by": incident.resolved_by,
        "note": incident.note,
    }


def release_out(release):
    return {
        "id": release.id,
        "project": release.project,
        "repo": release.repo,
        "commit_sha": release.commit_sha,
        "short_sha": release.commit_sha[:7],
        "message": release.message,
        "author": release.author,
        "committed_at": release.committed_at,
        "url": release.url,
        "synced_at": release.synced_at,
    }


def deployment_out(db, deployment, with_logs=False):
    from .models import User

    actor = db.query(User).filter(User.id == deployment.actor_id).first() if deployment.actor_id else None
    data = {
        "id": deployment.id,
        "project": deployment.project,
        "release_id": deployment.release_id,
        "commit_sha": deployment.release.commit_sha,
        "commit_message": deployment.release.message,
        "kind": deployment.kind,
        "mode": deployment.mode,
        "status": deployment.status,
        "actor_email": actor.email if actor else None,
        "started_at": deployment.started_at,
        "finished_at": deployment.finished_at,
        "duration_ms": deployment.duration_ms,
        "gate_note": deployment.gate_note,
        "current": deployment.current,
        "break_verify": deployment.break_verify,
        "logs": [],
    }
    if with_logs:
        data["logs"] = [
            {"seq": log.seq, "stage": log.stage, "level": log.level,
             "message": log.message, "created_at": log.created_at}
            for log in deployment.logs
        ]
    return data
