"""API surface: dashboard, public stats, services, releases, config, validation."""
from app.models import Release
from conftest import make_service


def test_public_stats_needs_no_auth(client, session):
    make_service(session)
    resp = client.get("/api/public/stats")
    assert resp.status_code == 200
    body = resp.json()
    assert body["services_total"] == 1
    assert body["services_live"] == 1
    assert body["overall_status"] in ("healthy", "unknown", "down", "degraded")


def test_dashboard_shape(client, session, admin_headers):
    make_service(session)
    resp = client.get("/api/dashboard", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    for key in ("overall_status", "services_total", "services_healthy",
                "avg_uptime_24h", "open_incidents", "services",
                "recent_deployments", "open_incident_list", "recent_releases"):
        assert key in body


def test_services_list_and_detail(client, session, admin_headers):
    svc = make_service(session)
    resp = client.get("/api/services", headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["uptime_pct"] is None  # no checks yet
    resp = client.get(f"/api/services/{svc.id}", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "OpsBridge API"


def test_unknown_service_404(client, admin_headers):
    assert client.get("/api/services/9999", headers=admin_headers).status_code == 404


def test_service_create_rejects_bad_url(client, admin_headers):
    resp = client.post("/api/services", json={
        "name": "Bad", "project": "x", "kind": "api", "live_url": "not-a-url"},
        headers=admin_headers)
    assert resp.status_code == 422


def test_check_now_on_pending_service_400(client, session, operator_headers):
    svc = make_service(session, project="qualitygate", name="QualityGate",
                       live_url="https://example.invalid/pending", health_url=None, status="pending")
    resp = client.post(f"/api/services/{svc.id}/check-now", headers=operator_headers)
    assert resp.status_code == 400


def test_simulate_toggle_and_audit(client, session, operator_headers):
    svc = make_service(session)
    resp = client.post(f"/api/services/{svc.id}/simulate", json={"simulate_down": True},
                       headers=operator_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["simulate_down"] is True
    resp = client.post(f"/api/services/{svc.id}/simulate", json={"simulate_down": False},
                       headers=operator_headers)
    assert resp.json()["simulate_down"] is False


def test_releases_list(client, session, admin_headers):
    session.add(Release(project="opsbridge", repo="alfrid420/opsbridge", commit_sha="a" * 40,
                        message="First", author="Monu"))
    session.add(Release(project="opsbridge", repo="alfrid420/opsbridge", commit_sha="b" * 40,
                        message="Second", author="Monu"))
    session.commit()
    resp = client.get("/api/releases?project=opsbridge", headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 2
    assert resp.json()[0]["short_sha"] == "b" * 7


def test_release_sync_uses_github(monkeypatch, client, session, operator_headers):
    import app.routers.releases as rel_router
    import app.github_client as gh
    make_service(session)
    monkeypatch.setattr(gh, "fetch_commits", lambda repo, per_page=10: [
        {"sha": "c" * 40, "message": "Synced", "author": "Monu", "committed_at": None, "url": "u"},
    ])
    monkeypatch.setattr(rel_router, "sync_releases", gh.sync_releases)
    resp = client.post("/api/releases/sync", json={"project": "opsbridge"}, headers=operator_headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["added"] == 1


def test_release_sync_unknown_project_404(client, operator_headers):
    resp = client.post("/api/releases/sync", json={"project": "nope"}, headers=operator_headers)
    assert resp.status_code == 404


def test_config_var_crud(client, admin_headers):
    resp = client.post("/api/projects/opsbridge/config",
                       json={"key": "API_URL", "value": "https://example.com"}, headers=admin_headers)
    assert resp.status_code == 201, resp.text
    var_id = resp.json()["id"]
    # Upsert same key updates instead of duplicating.
    resp = client.post("/api/projects/opsbridge/config",
                       json={"key": "API_URL", "value": "https://other.example"}, headers=admin_headers)
    assert resp.status_code == 201
    assert resp.json()["id"] == var_id
    resp = client.get("/api/projects/opsbridge/config", headers=admin_headers)
    assert len(resp.json()) == 1
    resp = client.delete(f"/api/projects/opsbridge/config/{var_id}", headers=admin_headers)
    assert resp.status_code == 204
    resp = client.get("/api/projects/opsbridge/config", headers=admin_headers)
    assert resp.json() == []


def test_audit_log_lists_actions(client, session, admin_headers):
    make_service(session)
    client.post("/api/services", json={
        "name": "Audit API", "project": "auditproj", "kind": "api",
        "live_url": "https://example.com"}, headers=admin_headers)
    resp = client.get("/api/audit", headers=admin_headers)
    assert resp.status_code == 200
    assert any(row["action"] == "service created" for row in resp.json())


def test_projects_overview(client, session, admin_headers):
    make_service(session)
    resp = client.get("/api/projects", headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    proj = resp.json()[0]
    assert proj["project"] == "opsbridge"
    assert proj["status"] == "live"
    assert proj["current_source"] in ("deployment", "auto-deploy-assumption", "none")
