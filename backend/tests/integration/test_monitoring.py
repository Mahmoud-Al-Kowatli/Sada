import datetime as dt
from uuid import uuid4

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import Delivery
from app.modules.administration.application.jobs import heartbeat


def test_dependency_readiness(monkeypatch, client):
    monkeypatch.setattr(get_settings(), "redis_limits", True)
    monkeypatch.setattr(get_settings(), "redis_url", "redis://127.0.0.1:1/0")
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503


def test_private_operations(client, admin, customer, reviewer):
    url = "/api/v1/admin/metrics"
    assert client.get(url).status_code == 401
    for user in (customer, reviewer):
        assert client.get(url, headers=user).status_code == 403
    assert "sada_reconciliation_issues -1" in client.get(url, headers=admin).text
    client.post("/api/v1/admin/reconciliations", headers=admin).raise_for_status()
    with SessionLocal() as db:
        heartbeat(db, uuid4(), "redis")
        db.add(
            Delivery(
                kind="case.opened",
                subject_id=uuid4(),
                due_at=dt.datetime.now(dt.UTC) - dt.timedelta(seconds=90),
            )
        )
        db.commit()
    r = client.get(url, headers=admin)
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    for value in [
        "sada_http_responses_total",
        "sada_workers_healthy 1",
        "sada_jobs_pending 1",
        "sada_job_lag_seconds 9",
        "sada_reconciliation_issues 0",
    ]:
        assert value in r.text
    assert "@" not in r.text and "/api/" not in r.text
