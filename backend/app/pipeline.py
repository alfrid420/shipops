"""Simulated deploy / rollback pipeline — labelled as such everywhere.

ShipOps has no Render/Vercel API access on the free tier, so it cannot
trigger a real deploy. The pipeline below is therefore a SIMULATION:
every stage except `verify` only writes log lines and waits a short
time. The `verify` stage is REAL — it runs a genuine HTTP health check
against the project's live services, and a failed verify fails the
deployment (the previous release stays current).

Nothing in this module ever claims a real deployment happened. Every
log line from a simulated stage is prefixed "[simulated]", and the
Deployment row stores mode="simulated".
"""
import time
from datetime import datetime, timezone

from .database import SessionLocal
from .healthcheck import perform_check
from .models import AuditLog, Deployment, Service

# Stage durations (seconds) — short on purpose: the demo should feel
# like a pipeline, not a loading screen.
STAGE_SLEEP = {"fetch": 0.6, "gate": 0.8, "build": 1.5, "push": 0.7, "deploy": 1.2, "redeploy": 1.2}


def _log(db, deployment, seq, stage, level, message):
    from .models import DeployLog

    db.add(DeployLog(deployment_id=deployment.id, seq=seq, stage=stage, level=level, message=message))
    db.commit()
    return seq + 1


def run_deployment(deployment_id: int):
    """Run one simulated deployment in a background thread."""
    db = SessionLocal()
    try:
        deployment = db.query(Deployment).filter(Deployment.id == deployment_id).first()
        if not deployment:
            return
        seq = 1
        started = datetime.now(timezone.utc)
        try:
            if deployment.kind == "rollback":
                seq = _run_rollback(db, deployment, seq)
            else:
                seq = _run_deploy(db, deployment, seq)
        except Exception as exc:  # noqa: BLE001 - a pipeline crash is a failed deploy, not a 500
            seq = _log(db, deployment, seq, "deploy", "error", f"[simulated] Pipeline crashed: {exc}")
            _finish(db, deployment, "failed", started, f"Pipeline error: {exc}")
            return
        _finish(db, deployment, deployment.status, started, deployment.gate_note)
    finally:
        db.close()


def _run_deploy(db, deployment, seq):
    release = deployment.release
    short = release.commit_sha[:7]
    seq = _log(db, deployment, seq, "fetch", "info",
               f"[simulated] Fetching commit {short} from github.com/{release.repo} …")
    time.sleep(STAGE_SLEEP["fetch"])

    # GATE (real logic): the commit must exist (it does — it is a synced
    # Release row) and the project must be live.
    live = db.query(Service).filter(Service.project == deployment.project, Service.status == "live").all()
    if not live:
        seq = _log(db, deployment, seq, "gate", "error",
                   "Gate FAILED: project has no live service yet — it is a slot, not a deployment target.")
        deployment.status = "blocked"
        deployment.gate_note = "Project is not live yet"
        db.commit()
        return seq
    seq = _log(db, deployment, seq, "gate", "info",
               f"Gate passed: commit {short} is a real synced GitHub commit; target {deployment.project} is live.")
    time.sleep(STAGE_SLEEP["gate"])

    seq = _log(db, deployment, seq, "build", "info",
               f"[simulated] Building Docker image shipops/{deployment.project}:{short} …")
    time.sleep(STAGE_SLEEP["build"])
    seq = _log(db, deployment, seq, "build", "info",
               f"[simulated] Image built: shipops/{deployment.project}:{short} (no real Docker build runs in this demo).")
    seq = _log(db, deployment, seq, "push", "info",
               f"[simulated] Pushing image shipops/{deployment.project}:{short} to the registry …")
    time.sleep(STAGE_SLEEP["push"])
    seq = _log(db, deployment, seq, "deploy", "info",
               f"[simulated] Rolling out image {short} to production (Render/Vercel) …")
    time.sleep(STAGE_SLEEP["deploy"])
    seq = _log(db, deployment, seq, "deploy", "info",
               "[simulated] Rollout finished. Running the REAL post-deploy health check …")
    return _verify(db, deployment, seq, live)


def _run_rollback(db, deployment, seq):
    release = deployment.release
    short = release.commit_sha[:7]
    seq = _log(db, deployment, seq, "fetch", "info",
               f"[simulated] Rollback: fetching known-good commit {short} from github.com/{release.repo} …")
    time.sleep(STAGE_SLEEP["fetch"])
    seq = _log(db, deployment, seq, "redeploy", "info",
               f"[simulated] Redeploying image shipops/{deployment.project}:{short} to production …")
    time.sleep(STAGE_SLEEP["redeploy"])
    live = db.query(Service).filter(Service.project == deployment.project, Service.status == "live").all()
    return _verify(db, deployment, seq, live)


def _verify(db, deployment, seq, live_services):
    """REAL verify stage: genuine HTTP health checks against live URLs."""
    if deployment.break_verify:
        seq = _log(db, deployment, seq, "verify", "error",
                   "[demo] Verify deliberately broken for this run — the real check was skipped on purpose.")
        deployment.status = "failed"
        deployment.gate_note = "Verify stage deliberately broken (demo control)"
        db.commit()
        return seq
    all_ok = True
    for service in live_services:
        check = perform_check(db, service)
        if check.ok:
            seq = _log(db, deployment, seq, "verify", "info",
                       f"[real] {service.name}: HTTP {check.status_code} in {check.latency_ms} ms — healthy.")
        else:
            all_ok = False
            detail = check.error or f"HTTP {check.status_code}"
            seq = _log(db, deployment, seq, "verify", "error",
                       f"[real] {service.name}: UNHEALTHY — {detail}")
    if all_ok:
        deployment.status = "succeeded"
        deployment.gate_note = "All live services healthy after rollout (real checks)"
        # This deployment becomes the current live one for the project.
        db.query(Deployment).filter(
            Deployment.project == deployment.project,
            Deployment.id != deployment.id,
            Deployment.current.is_(True),
        ).update({"current": False})
        deployment.current = True
    else:
        deployment.status = "failed"
        deployment.gate_note = "Post-deploy health check failed — previous release stays live"
    db.commit()
    return seq


def _finish(db, deployment, status, started, note):
    deployment.status = status
    deployment.finished_at = datetime.now(timezone.utc)
    deployment.duration_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)
    if note:
        deployment.gate_note = note
    db.add(AuditLog(
        actor_id=deployment.actor_id,
        action=f"{deployment.kind} {status}",
        target=f"{deployment.project}@{deployment.release.commit_sha[:7]}",
        detail=f"Simulated {deployment.kind} {status}. {note or ''}".strip(),
    ))
    db.commit()
