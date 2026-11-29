"""Test setup: temp SQLite DB, app with overridden get_db, auth helpers."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.auth import hash_password  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Service, User  # noqa: E402


@pytest.fixture()
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture()
def engine(db_path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    sess = TestingSession()
    yield sess
    sess.close()


@pytest.fixture()
def client(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override():
        sess = TestingSession()
        try:
            yield sess
        finally:
            sess.close()

    app.dependency_overrides[get_db] = _override
    # Plain TestClient (no context manager) so startup events — the
    # health-checker thread and the GitHub sync — do NOT run in tests.
    c = TestClient(app, raise_server_exceptions=False)
    yield c
    app.dependency_overrides.clear()


def make_user(session, email, role="admin", password="pw123456"):
    user = User(email=email, name=email.split("@")[0], role=role,
                password_hash=hash_password(password))
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_service(session, name="OpsBridge API", project="opsbridge", kind="api",
                 live_url="https://opsbridge-api-ad4b.onrender.com",
                 health_url="https://opsbridge-api-ad4b.onrender.com/health",
                 status="live", repo="alfrid420/opsbridge"):
    service = Service(name=name, project=project, kind=kind, repo=repo,
                      live_url=live_url, health_url=health_url, status=status)
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


@pytest.fixture()
def users(session):
    return {
        "admin": make_user(session, "admin@shipops.demo", "admin"),
        "operator": make_user(session, "operator@shipops.demo", "operator"),
        "viewer": make_user(session, "viewer@shipops.demo", "viewer"),
    }


def auth_headers(client, email, password="pw123456"):
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture()
def admin_headers(client, users):
    return auth_headers(client, "admin@shipops.demo")


@pytest.fixture()
def operator_headers(client, users):
    return auth_headers(client, "operator@shipops.demo")


@pytest.fixture()
def viewer_headers(client, users):
    return auth_headers(client, "viewer@shipops.demo")
