"""Real health checking.

Every check here is a genuine HTTP request against a live URL, and the
result (status code, latency, error) is stored as measured. The ONLY
exception is a service with simulate_down on: that records a SIMULATED
failure without contacting the real service, and the row is flagged
simulated=True so it never pollutes uptime or latency stats.
"""
import threading
import time
from datetime import datetime, timedelta, timezone

import httpx

from .config import (
    CHECK_INTERVAL_SECONDS,
    CHECK_TIMEOUT_SECONDS,
    HEALTH_HISTORY_KEEP,
    INCIDENT_FAILURE_THRESHOLD,
)
from .database import SessionLocal
from .httpclient import make_client
from .models import HealthCheck, Incident, Service


def check_url(url: str, timeout: float = CHECK_TIMEOUT_SECONDS):
    """One real HTTP GET. Returns (status_code, latency_ms, error)."""
    started = time.monotonic()
    try:
        with make_client(timeout) as client:
            resp = client.get(url, follow_redirects=True)
        latency = int((time.monotonic() - started) * 1000)
        return resp.status_code, latency, None
    except httpx.TimeoutException:
        return None, int((time.monotonic() - started) * 1000), "request timed out"
    except httpx.HTTPError as exc:
        return None, int((time.monotonic() - started) * 1000), str(exc)[:200]


def perform_check(db, service: Service, client=None) -> HealthCheck:
    """Run one check for a service, store it, maintain its incidents.

    `client` is an injectable (status_code, latency_ms, error) callable
    used by tests so no network is needed there. In production it is
    None and check_url does a real request.
    """
    if service.simulate_down:
        check = HealthCheck(
            service_id=service.id,
            status_code=None,
            latency_ms=None,
            ok=False,
            error="Simulated outage — toggled in ShipOps; the real service was not contacted.",
            simulated=True,
        )
    else:
        url = service.health_url or service.live_url
        if client is not None:
            status_code, latency_ms, error = client(url)
        else:
            status_code, latency_ms, error = check_url(url)
        ok = status_code is not None and 200 <= status_code < 400
        check = HealthCheck(
            service_id=service.id,
            status_code=status_code,
            latency_ms=latency_ms,
            ok=ok,
            error=error,
            simulated=False,
        )
    db.add(check)
    db.commit()
    db.refresh(check)
    _update_incidents(db, service, check)
    _prune_history(db, service.id)
    return check


def _recent_checks(db, service_id: int, limit: int = 10):
    return (
        db.query(HealthCheck)
        .filter(HealthCheck.service_id == service_id)
        .order_by(HealthCheck.id.desc())
        .limit(limit)
        .all()
    )


def _update_incidents(db, service: Service, latest: HealthCheck):
    """Open an incident after N consecutive failures; resolve on success."""
    open_inc = (
        db.query(Incident)
        .filter(Incident.service_id == service.id, Incident.resolved_at.is_(None))
        .first()
    )
    if latest.ok:
        if open_inc:
            open_inc.resolved_at = datetime.now(timezone.utc)
            open_inc.resolved_by = "auto"
            db.commit()
        return
    recent = _recent_checks(db, service.id, INCIDENT_FAILURE_THRESHOLD)
    failures = 0
    for row in recent:
        if row.ok:
            break
        failures += 1
    if failures >= INCIDENT_FAILURE_THRESHOLD and not open_inc:
        kind = "simulated-down" if latest.simulated else "down"
        db.add(
            Incident(
                service_id=service.id,
                kind=kind,
                failure_count=failures,
                note=latest.error or f"HTTP {latest.status_code}",
            )
        )
        db.commit()
    elif open_inc:
        open_inc.failure_count = failures
        db.commit()


def _prune_history(db, service_id: int):
    """Keep only the newest HEALTH_HISTORY_KEEP rows per service."""
    ids = [
        row.id
        for row in db.query(HealthCheck.id)
        .filter(HealthCheck.service_id == service_id)
        .order_by(HealthCheck.id.desc())
        .limit(HEALTH_HISTORY_KEEP)
        .all()
    ]
    if ids:
        db.query(HealthCheck).filter(
            HealthCheck.service_id == service_id, ~HealthCheck.id.in_(ids)
        ).delete(synchronize_session=False)
        db.commit()


def _percentile(sorted_values, pct: float):
    if not sorted_values:
        return None
    idx = min(len(sorted_values) - 1, int(len(sorted_values) * pct))
    return sorted_values[idx]


def service_stats(db, service: Service, hours: int = 24):
    """Uptime + latency from REAL checks only (simulated rows excluded).

    Returns dict with uptime_pct (None when no real checks yet),
    p50_ms / p95_ms (None when no successful real checks), last check,
    consecutive real failures, and total real checks in the window.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    rows = (
        db.query(HealthCheck)
        .filter(HealthCheck.service_id == service.id, HealthCheck.simulated.is_(False))
        .order_by(HealthCheck.id.desc())
        .limit(HEALTH_HISTORY_KEEP)
        .all()
    )
    window = [r for r in rows if r.checked_at is not None and _as_aware(r.checked_at) >= since]
    total = len(window)
    if total == 0:
        last = rows[0] if rows else None
        return {
            "uptime_pct": None, "p50_ms": None, "p95_ms": None,
            "checks": 0, "last_check": last, "consecutive_failures": 0,
        }
    ok_count = sum(1 for r in window if r.ok)
    latencies = sorted(r.latency_ms for r in window if r.ok and r.latency_ms is not None)
    consecutive = 0
    for r in rows:  # newest first; count failures until first success
        if r.ok:
            break
        consecutive += 1
    return {
        "uptime_pct": round(100.0 * ok_count / total, 1),
        "p50_ms": _percentile(latencies, 0.5),
        "p95_ms": _percentile(latencies, 0.95),
        "checks": total,
        "last_check": rows[0],
        "consecutive_failures": consecutive,
    }


def _as_aware(dt):
    """SQLite stores datetimes naive; treat them as UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def check_all_services():
    """One pass over every live service. Used by the background loop."""
    db = SessionLocal()
    try:
        services = db.query(Service).filter(Service.status == "live").all()
        for service in services:
            try:
                perform_check(db, service)
            except Exception as exc:  # noqa: BLE001 - one bad service must not stop the loop
                print(f"Health check failed for {service.name}: {exc}")
    finally:
        db.close()


def checker_loop():
    """Background thread: check every live service on an interval."""
    time.sleep(5)  # let startup finish first
    while True:
        try:
            check_all_services()
        except Exception as exc:  # noqa: BLE001 - the loop must never die
            print(f"Health checker loop error: {exc}")
        time.sleep(CHECK_INTERVAL_SECONDS)


def start_checker_thread():
    thread = threading.Thread(target=checker_loop, daemon=True, name="shipops-health-checker")
    thread.start()
    return thread
