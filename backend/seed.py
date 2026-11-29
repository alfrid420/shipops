"""Seed demo data for ShipOps.

Seeded: demo users (3 roles) and the service registry — 5 LIVE services
(the two deployed projects, frontend + API each, plus QualityGate, a
single Render service serving UI + API) and 1 SLOT (ClientOps: does not
exist yet).

Deliberately NOT seeded: health-check history, deployments, incidents.
Health checks are real measurements that start accumulating from the
first minute the app runs, releases are real GitHub commits synced on
startup, and deployments only exist once someone runs one — so the
history a recruiter sees is real activity, not invented past events.
"""
from app.auth import hash_password
from app.models import ConfigVar, Service, User
from app.security import encrypt_value

DEMO_PASSWORD = "demo1234"

USERS = [
    ("admin@shipops.demo", "Ada Admin", "admin"),
    ("operator@shipops.demo", "Omar Operator", "operator"),
    ("viewer@shipops.demo", "Vera Viewer", "viewer"),
]

SERVICES = [
    # name, project, kind, repo, live_url, health_url, status
    ("OpsBridge Frontend", "opsbridge", "frontend", "alfrid420/opsbridge",
     "https://opsbridge-orpin.vercel.app", None, "live"),
    ("OpsBridge API", "opsbridge", "api", "alfrid420/opsbridge",
     "https://opsbridge-api-ad4b.onrender.com", "https://opsbridge-api-ad4b.onrender.com/health", "live"),
    ("IntegrationHub Frontend", "integrationhub", "frontend", "alfrid420/integrationhub",
     "https://integrationhub-bay.vercel.app", None, "live"),
    ("IntegrationHub API", "integrationhub", "api", "alfrid420/integrationhub",
     "https://integrationhub-api-o7vg.onrender.com", "https://integrationhub-api-o7vg.onrender.com/health", "live"),
    ("QualityGate", "qualitygate", "frontend", "alfrid420/qualitygate",
     "https://qualitygate-ej32.onrender.com", None, "live"),
    ("ClientOps", "clientops", "frontend", None,
     "", None, "future"),
]

# Demo config vars (values are demo-only placeholders, encrypted at rest).
CONFIG_VARS = [
    ("opsbridge", "VITE_API_URL", "https://opsbridge-api-ad4b.onrender.com"),
    ("opsbridge", "OPSBRIDGE_SECRET_KEY", "demo-only-render-generated"),
    ("integrationhub", "VITE_API_URL", "https://integrationhub-api-o7vg.onrender.com"),
    ("integrationhub", "INTEGRATIONHUB_SECRET_KEY", "demo-only-render-generated"),
]


def seed_demo(db):
    if db.query(User).count() > 0:
        return
    for email, name, role in USERS:
        db.add(User(email=email, name=name, role=role, password_hash=hash_password(DEMO_PASSWORD)))
    for name, project, kind, repo, live_url, health_url, status in SERVICES:
        db.add(Service(name=name, project=project, kind=kind, repo=repo,
                       live_url=live_url or "https://example.invalid/pending",
                       health_url=health_url, status=status))
    for project, key, value in CONFIG_VARS:
        db.add(ConfigVar(project=project, key=key, value_enc=encrypt_value(value)))
    db.commit()
    print(f"Seeded {len(USERS)} users, {len(SERVICES)} services, {len(CONFIG_VARS)} config vars.")
