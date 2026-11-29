"""Pydantic schemas for requests and responses."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str

    class Config:
        from_attributes = True


class HealthCheckOut(BaseModel):
    id: int
    service_id: int
    checked_at: datetime
    status_code: Optional[int]
    latency_ms: Optional[int]
    ok: bool
    error: Optional[str]
    simulated: bool

    class Config:
        from_attributes = True


class ServiceOut(BaseModel):
    id: int
    name: str
    project: str
    kind: str
    repo: Optional[str]
    live_url: str
    health_url: Optional[str]
    environment: str
    status: str
    simulate_down: bool
    uptime_pct: Optional[float] = None
    p50_ms: Optional[int] = None
    p95_ms: Optional[int] = None
    checks_24h: int = 0
    last_check: Optional[HealthCheckOut] = None
    consecutive_failures: int = 0

    class Config:
        from_attributes = True


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    project: str = Field(min_length=1, max_length=80)
    kind: str = Field(pattern="^(frontend|api)$")
    repo: Optional[str] = None
    live_url: str = Field(min_length=1, max_length=500)
    health_url: Optional[str] = None
    status: str = Field(default="live", pattern="^(live|pending|future)$")


class IncidentOut(BaseModel):
    id: int
    service_id: int
    service_name: Optional[str] = None
    started_at: datetime
    resolved_at: Optional[datetime]
    kind: str
    failure_count: int
    resolved_by: Optional[str]
    note: Optional[str]

    class Config:
        from_attributes = True


class ReleaseOut(BaseModel):
    id: int
    project: str
    repo: str
    commit_sha: str
    short_sha: str = ""
    message: str
    author: Optional[str]
    committed_at: Optional[datetime]
    url: Optional[str]
    synced_at: datetime

    class Config:
        from_attributes = True


class DeployLogOut(BaseModel):
    seq: int
    stage: str
    level: str
    message: str
    created_at: datetime

    class Config:
        from_attributes = True


class DeploymentOut(BaseModel):
    id: int
    project: str
    release_id: int
    commit_sha: str = ""
    commit_message: str = ""
    kind: str
    mode: str
    status: str
    actor_email: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime]
    duration_ms: Optional[int]
    gate_note: Optional[str]
    current: bool
    break_verify: bool
    logs: List[DeployLogOut] = []

    class Config:
        from_attributes = True


class DeployRequest(BaseModel):
    release_id: int
    break_verify: bool = False


class RollbackRequest(BaseModel):
    release_id: int


class ConfigVarCreate(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=2000)


class ConfigVarOut(BaseModel):
    id: int
    project: str
    key: str
    masked_value: str
    updated_at: datetime

    class Config:
        from_attributes = True


class AuditOut(BaseModel):
    id: int
    actor_email: Optional[str] = None
    action: str
    target: str
    detail: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ProjectOut(BaseModel):
    project: str
    repo: Optional[str]
    status: str  # live | pending | future
    current_sha: Optional[str] = None
    current_source: Optional[str] = None  # deployment | auto-deploy-assumption | none
    services: List[ServiceOut] = []
    releases: List[ReleaseOut] = []
