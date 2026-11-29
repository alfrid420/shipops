"""RBAC + auth: roles enforced server-side, login limits."""
from app.models import User
from conftest import make_service


def test_unauthenticated_services_401(client):
    assert client.get("/api/services").status_code == 401


def test_login_success_and_me(client, users):
    resp = client.post("/api/auth/login", json={"email": "admin@shipops.demo", "password": "pw123456"})
    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "admin"
    token = resp.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@shipops.demo"


def test_login_wrong_password_401(client, users):
    resp = client.post("/api/auth/login", json={"email": "admin@shipops.demo", "password": "nope"})
    assert resp.status_code == 401


def test_expired_or_bad_token_401(client):
    resp = client.get("/api/services", headers={"Authorization": "Bearer not-a-token"})
    assert resp.status_code == 401


def test_viewer_cannot_deploy(client, session, viewer_headers):
    make_service(session)
    resp = client.post("/api/deployments", json={"release_id": 1}, headers=viewer_headers)
    assert resp.status_code == 403


def test_operator_cannot_deploy(client, session, operator_headers):
    make_service(session)
    resp = client.post("/api/deployments", json={"release_id": 1}, headers=operator_headers)
    assert resp.status_code == 403


def test_viewer_cannot_check_now(client, session, viewer_headers):
    svc = make_service(session)
    resp = client.post(f"/api/services/{svc.id}/check-now", headers=viewer_headers)
    assert resp.status_code == 403


def test_operator_can_check_now_with_fake_http(client, session, operator_headers, monkeypatch):
    import app.routers.services as svc_router
    import app.healthcheck as hc

    def fake_perform(db, service, client=None):
        from app.models import HealthCheck
        check = HealthCheck(service_id=service.id, status_code=200, latency_ms=33,
                            ok=True, error=None, simulated=False)
        db.add(check)
        db.commit()
        db.refresh(check)
        return check

    monkeypatch.setattr(hc, "perform_check", fake_perform)
    monkeypatch.setattr(svc_router, "perform_check", fake_perform)
    svc = make_service(session)
    resp = client.post(f"/api/services/{svc.id}/check-now", headers=operator_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["check"]["status_code"] == 200


def test_admin_can_create_service(client, admin_headers):
    resp = client.post("/api/services", json={
        "name": "New API", "project": "newproj", "kind": "api",
        "live_url": "https://example.com", "status": "live"}, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "New API"


def test_viewer_cannot_create_service(client, viewer_headers):
    resp = client.post("/api/services", json={
        "name": "New API", "project": "newproj", "kind": "api",
        "live_url": "https://example.com"}, headers=viewer_headers)
    assert resp.status_code == 403


def test_login_lockout_after_five_failures(client, users):
    # A fresh email, so earlier tests' failed attempts cannot interfere.
    for _ in range(5):
        assert client.post("/api/auth/login",
                           json={"email": "lockout-test@shipops.demo", "password": "wrong"}).status_code == 401
    resp = client.post("/api/auth/login", json={"email": "lockout-test@shipops.demo", "password": "wrong"})
    assert resp.status_code == 429
