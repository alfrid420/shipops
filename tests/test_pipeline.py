"""Simulated pipeline: stages, gate, verify, rollback, concurrency rules."""
import time

import pytest

import app.pipeline as pipeline
from app.models import Deployment, Release
from conftest import make_service, make_user


class StubCheck:
    def __init__(self, ok=True, status_code=200, latency_ms=42, error=None):
        self.ok = ok
        self.status_code = status_code
        self.latency_ms = latency_ms
        self.error = error


@pytest.fixture(autouse=True)
def fast_pipeline(monkeypatch, engine):
    """No sleeps in tests; verify uses a stubbed real check; the pipeline
    gets its own session from the test engine (never the real DB)."""
    from sqlalchemy.orm import sessionmaker
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "fetch", 0)
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "gate", 0)
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "build", 0)
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "push", 0)
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "deploy", 0)
    monkeypatch.setitem(pipeline.STAGE_SLEEP, "redeploy", 0)
    monkeypatch.setattr(pipeline, "SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(pipeline, "perform_check",
                        lambda db, service: StubCheck(ok=True, status_code=200))


def make_release(session, project="opsbridge", sha="a" * 40, message="Add thing"):
    rel = Release(project=project, repo="alfrid420/opsbridge", commit_sha=sha,
                  message=message, author="Monu", url="https://github.com/x")
    session.add(rel)
    session.commit()
    session.refresh(rel)
    return rel


def run_and_wait(client, dep_id, headers, timeout=10):
    """Poll until the background pipeline finishes."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/deployments/{dep_id}", headers=headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        if data["status"] != "running":
            return data
        time.sleep(0.2)
    raise AssertionError("deployment did not finish in time")


def test_deploy_succeeds_and_becomes_current(client, session, admin_headers):
    make_service(session)
    rel = make_release(session)
    resp = client.post("/api/deployments", json={"release_id": rel.id}, headers=admin_headers)
    assert resp.status_code == 202, resp.text
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "succeeded"
    assert data["mode"] == "simulated"
    assert data["current"] is True
    assert data["duration_ms"] is not None
    stages = [log["stage"] for log in data["logs"]]
    assert stages == ["fetch", "gate", "build", "build", "push", "deploy", "deploy", "verify"]
    # Every simulated stage is labelled; verify is real.
    simulated = [log for log in data["logs"] if log["stage"] in ("fetch", "build", "push", "deploy")]
    assert all("[simulated]" in log["message"] for log in simulated)
    verify = [log for log in data["logs"] if log["stage"] == "verify"][0]
    assert "[real]" in verify["message"]


def test_deploy_to_pending_project_is_rejected(client, session, admin_headers):
    make_service(session, project="qualitygate", name="QualityGate",
                 live_url="https://example.invalid/pending", health_url=None, status="pending")
    rel = make_release(session, project="qualitygate", sha="b" * 40)
    resp = client.post("/api/deployments", json={"release_id": rel.id}, headers=admin_headers)
    assert resp.status_code == 400
    assert "not live yet" in resp.text


def test_deploy_unknown_release_404(client, session, admin_headers):
    make_service(session)
    resp = client.post("/api/deployments", json={"release_id": 9999}, headers=admin_headers)
    assert resp.status_code == 404


def test_concurrent_deploy_same_project_conflicts(client, session, admin_headers):
    make_service(session)
    rel = make_release(session)
    # A running deployment already exists for the project.
    session.add(Deployment(project="opsbridge", release_id=rel.id, kind="deploy",
                           mode="simulated", status="running", actor_id=1))
    session.commit()
    resp = client.post("/api/deployments", json={"release_id": rel.id}, headers=admin_headers)
    assert resp.status_code == 409


def test_break_verify_fails_deploy_and_keeps_previous_current(client, session, admin_headers):
    make_service(session)
    old = make_release(session, sha="c" * 40, message="Old release")
    resp = client.post("/api/deployments", json={"release_id": old.id}, headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "succeeded" and data["current"] is True
    new = make_release(session, sha="d" * 40, message="New release")
    resp = client.post("/api/deployments", json={"release_id": new.id, "break_verify": True},
                       headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "failed"
    assert data["current"] is False
    assert "deliberately broken" in (data["gate_note"] or "")
    # The old release is still the current one.
    current = session.query(Deployment).filter(Deployment.current.is_(True)).first()
    assert current.release_id == old.id


def test_verify_failure_fails_deploy(client, session, admin_headers, monkeypatch):
    monkeypatch.setattr(pipeline, "perform_check",
                        lambda db, service: StubCheck(ok=False, status_code=503, error="down"))
    make_service(session)
    rel = make_release(session)
    resp = client.post("/api/deployments", json={"release_id": rel.id}, headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "failed"
    assert "previous release stays live" in (data["gate_note"] or "")


def test_rollback_to_older_release_works(client, session, admin_headers):
    make_service(session)
    from datetime import datetime, timezone
    old = make_release(session, sha="e" * 40, message="Old")
    old.committed_at = datetime(2026, 11, 28, tzinfo=timezone.utc)
    new = make_release(session, sha="f" * 40, message="New")
    new.committed_at = datetime(2026, 11, 29, tzinfo=timezone.utc)
    session.commit()
    resp = client.post("/api/deployments", json={"release_id": new.id}, headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "succeeded"
    resp = client.post(f"/api/deployments/{data['id']}/rollback",
                       json={"release_id": old.id}, headers=admin_headers)
    assert resp.status_code == 202, resp.text
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    assert data["status"] == "succeeded"
    assert data["kind"] == "rollback"
    assert data["current"] is True


def test_rollback_to_current_release_rejected(client, session, admin_headers):
    make_service(session)
    rel = make_release(session)
    resp = client.post("/api/deployments", json={"release_id": rel.id}, headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    resp = client.post(f"/api/deployments/{data['id']}/rollback",
                       json={"release_id": rel.id}, headers=admin_headers)
    assert resp.status_code == 400
    assert "already the current" in resp.text


def test_rollback_to_newer_release_rejected(client, session, admin_headers):
    make_service(session)
    from datetime import datetime, timezone
    old = make_release(session, sha="1" * 40, message="Old")
    old.committed_at = datetime(2026, 11, 28, tzinfo=timezone.utc)
    new = make_release(session, sha="2" * 40, message="New")
    new.committed_at = datetime(2026, 11, 29, tzinfo=timezone.utc)
    session.commit()
    resp = client.post("/api/deployments", json={"release_id": old.id}, headers=admin_headers)
    data = run_and_wait(client, resp.json()["id"], admin_headers)
    resp = client.post(f"/api/deployments/{data['id']}/rollback",
                       json={"release_id": new.id}, headers=admin_headers)
    assert resp.status_code == 400
    assert "older than the current" in resp.text
