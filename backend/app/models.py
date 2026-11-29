"""ShipOps models.

Design notes (honesty matters here more than anywhere else):
- HealthCheck rows are REAL measurements: one row per actual HTTP check
  against a live URL. Simulated-outage checks are stored with
  simulated=True and are EXCLUDED from uptime/latency stats.
- Deployment rows are SIMULATED pipelines (mode="simulated"): ShipOps
  has no Render/Vercel API access on the free tier, so no real deploy
  ever happens. The only real step inside a pipeline is the verify
  stage, which runs a genuine HTTP health check. Seeded history is
  deliberately NOT created — deployments only exist once someone runs
  one, so the history a recruiter sees is real activity, not fiction.
- Release rows are REAL GitHub commits, synced from the public API.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def _now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="viewer")  # admin/operator/viewer
    created_at = Column(DateTime, default=_now, nullable=False)


class Service(Base):
    """One deployable unit of the ecosystem: a frontend or an API."""

    __tablename__ = "services"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)  # e.g. "OpsBridge API"
    project = Column(String, nullable=False, index=True)  # opsbridge/integrationhub/...
    kind = Column(String, nullable=False)  # frontend | api
    repo = Column(String, nullable=True)  # e.g. alfrid420/opsbridge
    live_url = Column(String, nullable=False)
    health_url = Column(String, nullable=True)  # defaults to live_url
    environment = Column(String, nullable=False, default="production")
    # live = deployed and checked; pending = built, not hosted yet;
    # future = does not exist yet. Pending/future services are slots.
    status = Column(String, nullable=False, default="live")
    # Demo control: when on, health checks record a SIMULATED failure
    # without contacting the real service. Clearly labelled everywhere.
    simulate_down = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=_now, nullable=False)

    checks = relationship("HealthCheck", back_populates="service", cascade="all, delete-orphan")
    incidents = relationship("Incident", back_populates="service", cascade="all, delete-orphan")


class HealthCheck(Base):
    __tablename__ = "health_checks"

    id = Column(Integer, primary_key=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False, index=True)
    checked_at = Column(DateTime, default=_now, nullable=False, index=True)
    status_code = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    ok = Column(Boolean, nullable=False)
    error = Column(String, nullable=True)
    simulated = Column(Boolean, nullable=False, default=False)

    service = relationship("Service", back_populates="checks")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    service_id = Column(Integer, ForeignKey("services.id"), nullable=False, index=True)
    started_at = Column(DateTime, default=_now, nullable=False)
    resolved_at = Column(DateTime, nullable=True)
    kind = Column(String, nullable=False)  # down | simulated-down
    failure_count = Column(Integer, nullable=False, default=0)
    resolved_by = Column(String, nullable=True)  # auto | manual
    note = Column(String, nullable=True)

    service = relationship("Service", back_populates="incidents")


class Release(Base):
    """A real commit synced from GitHub. A release candidate."""

    __tablename__ = "releases"
    __table_args__ = (UniqueConstraint("project", "commit_sha", name="uq_release_project_sha"),)

    id = Column(Integer, primary_key=True)
    project = Column(String, nullable=False, index=True)
    repo = Column(String, nullable=False)
    commit_sha = Column(String, nullable=False)
    message = Column(String, nullable=False)
    author = Column(String, nullable=True)
    committed_at = Column(DateTime, nullable=True)
    url = Column(String, nullable=True)
    synced_at = Column(DateTime, default=_now, nullable=False)


class Deployment(Base):
    __tablename__ = "deployments"

    id = Column(Integer, primary_key=True)
    project = Column(String, nullable=False, index=True)
    release_id = Column(Integer, ForeignKey("releases.id"), nullable=False)
    kind = Column(String, nullable=False, default="deploy")  # deploy | rollback
    mode = Column(String, nullable=False, default="simulated")
    status = Column(String, nullable=False, default="running")
    # running | succeeded | failed | blocked
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    started_at = Column(DateTime, default=_now, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    gate_note = Column(String, nullable=True)
    # True while this deployment is the current live one for its project.
    current = Column(Boolean, nullable=False, default=False)
    # Demo control: deliberately fail the verify stage.
    break_verify = Column(Boolean, nullable=False, default=False)

    release = relationship("Release")
    logs = relationship(
        "DeployLog", back_populates="deployment", cascade="all, delete-orphan",
        order_by="DeployLog.seq",
    )


class DeployLog(Base):
    __tablename__ = "deploy_logs"

    id = Column(Integer, primary_key=True)
    deployment_id = Column(Integer, ForeignKey("deployments.id"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)
    stage = Column(String, nullable=False)  # fetch | gate | build | push | deploy | verify
    level = Column(String, nullable=False, default="info")  # info | warn | error
    message = Column(String, nullable=False)
    created_at = Column(DateTime, default=_now, nullable=False)

    deployment = relationship("Deployment", back_populates="logs")


class ConfigVar(Base):
    """Environment-specific setting. Value is Fernet-encrypted at rest
    and NEVER returned in full by the API — only a masked preview."""

    __tablename__ = "config_vars"
    __table_args__ = (UniqueConstraint("project", "key", name="uq_config_project_key"),)

    id = Column(Integer, primary_key=True)
    project = Column(String, nullable=False, index=True)
    key = Column(String, nullable=False)
    value_enc = Column(Text, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, default=_now, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String, nullable=False)
    target = Column(String, nullable=False)
    detail = Column(String, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)
