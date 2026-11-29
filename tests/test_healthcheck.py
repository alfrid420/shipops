"""Health checks, uptime stats, incident rules — all with a fake HTTP client."""
from datetime import datetime, timedelta, timezone

import pytest

from app.healthcheck import perform_check, service_stats
from app.models import HealthCheck, Incident
from conftest import make_service


class FakeClient:
    """Callable returning canned (status_code, latency_ms, error)."""

    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        if self.results:
            return self.results.pop(0)
        return (200, 42, None)


def test_check_ok_200(session):
    svc = make_service(session)
    check = perform_check(session, svc, client=FakeClient([(200, 120, None)]))
    assert check.ok is True
    assert check.status_code == 200
    assert check.latency_ms == 120
    assert check.simulated is False


def test_check_non_200_is_not_ok(session):
    svc = make_service(session)
    check = perform_check(session, svc, client=FakeClient([(503, 90, None)]))
    assert check.ok is False
    assert check.status_code == 503


def test_check_timeout_is_not_ok(session):
    svc = make_service(session)
    check = perform_check(session, svc, client=FakeClient([(None, 10000, "request timed out")]))
    assert check.ok is False
    assert check.error == "request timed out"
    assert check.status_code is None


def test_check_connection_error(session):
    svc = make_service(session)
    check = perform_check(session, svc, client=FakeClient([(None, 5, "connection refused")]))
    assert check.ok is False
    assert "connection refused" in check.error


def test_simulated_down_never_calls_http(session):
    svc = make_service(session)
    svc.simulate_down = True
    session.commit()
    fake = FakeClient([(200, 10, None)])
    check = perform_check(session, svc, client=fake)
    assert fake.calls == []  # real service never contacted
    assert check.ok is False
    assert check.simulated is True
    assert "Simulated outage" in check.error


def test_two_consecutive_failures_open_incident(session):
    svc = make_service(session)
    perform_check(session, svc, client=FakeClient([(500, 10, None)]))
    assert session.query(Incident).count() == 0  # one failure is not enough
    perform_check(session, svc, client=FakeClient([(500, 10, None)]))
    incidents = session.query(Incident).all()
    assert len(incidents) == 1
    assert incidents[0].kind == "down"
    assert incidents[0].resolved_at is None
    assert incidents[0].failure_count == 2


def test_simulated_failures_open_simulated_incident(session):
    svc = make_service(session)
    svc.simulate_down = True
    session.commit()
    perform_check(session, svc, client=FakeClient([]))
    perform_check(session, svc, client=FakeClient([]))
    incident = session.query(Incident).first()
    assert incident is not None
    assert incident.kind == "simulated-down"


def test_success_resolves_open_incident(session):
    svc = make_service(session)
    perform_check(session, svc, client=FakeClient([(500, 10, None)]))
    perform_check(session, svc, client=FakeClient([(500, 10, None)]))
    incident = session.query(Incident).first()
    assert incident.resolved_at is None
    perform_check(session, svc, client=FakeClient([(200, 10, None)]))
    session.refresh(incident)
    assert incident.resolved_at is not None
    assert incident.resolved_by == "auto"


def test_uptime_all_ok_is_100(session):
    svc = make_service(session)
    for _ in range(4):
        perform_check(session, svc, client=FakeClient([(200, 50, None)]))
    stats = service_stats(session, svc)
    assert stats["uptime_pct"] == 100.0
    assert stats["checks"] == 4
    assert stats["p50_ms"] == 50


def test_uptime_mixed_is_50(session):
    svc = make_service(session)
    perform_check(session, svc, client=FakeClient([(200, 50, None)]))
    perform_check(session, svc, client=FakeClient([(500, 50, None)]))
    stats = service_stats(session, svc)
    assert stats["uptime_pct"] == 50.0


def test_uptime_no_checks_is_none(session):
    svc = make_service(session)
    stats = service_stats(session, svc)
    assert stats["uptime_pct"] is None
    assert stats["checks"] == 0


def test_uptime_excludes_simulated_rows(session):
    svc = make_service(session)
    perform_check(session, svc, client=FakeClient([(200, 50, None)]))
    svc.simulate_down = True
    session.commit()
    perform_check(session, svc, client=FakeClient([]))
    perform_check(session, svc, client=FakeClient([]))
    stats = service_stats(session, svc)
    assert stats["uptime_pct"] == 100.0  # simulated failures must not count
    assert stats["checks"] == 1


def test_latency_percentiles(session):
    svc = make_service(session)
    for ms in (10, 20, 30, 40, 100):
        perform_check(session, svc, client=FakeClient([(200, ms, None)]))
    stats = service_stats(session, svc)
    assert stats["p50_ms"] == 30
    assert stats["p95_ms"] == 100


def test_old_checks_fall_out_of_window(session):
    svc = make_service(session)
    old = HealthCheck(service_id=svc.id, checked_at=datetime.now(timezone.utc) - timedelta(hours=25),
                      status_code=500, latency_ms=10, ok=False, simulated=False)
    session.add(old)
    session.commit()
    perform_check(session, svc, client=FakeClient([(200, 10, None)]))
    stats = service_stats(session, svc)
    assert stats["checks"] == 1  # the 25h-old failure is outside the 24h window
    assert stats["uptime_pct"] == 100.0
