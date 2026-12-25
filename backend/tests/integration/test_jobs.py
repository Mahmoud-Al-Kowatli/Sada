from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4

import pytest
from redis.exceptions import RedisError
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import AuditLog, Delivery
from app.modules.administration.application.jobs import heartbeat
from app.services import delivery
from scripts.worker import take
from tests.integration.test_inbox_statements import rows

url = "/api/v1/admin/jobs"


def test_recovery_and_worker_mode(client, customer, admin, reviewer, monkeypatch):
    job = Delivery(kind="case.opened", subject_id=uuid4(), attempts=3)
    with SessionLocal.begin() as db:
        db.add(job)
    key = job.event_id
    queue = Mock()
    queue.spop.side_effect = RedisError()
    assert take(queue) == (key, "database")
    queue.spop.side_effect = [None, str(key)]
    assert take(queue) == (key, "redis")
    with SessionLocal() as db:
        heartbeat(db, uuid4(), "database")
    monkeypatch.setattr(delivery, "dispatch", Mock(side_effect=RuntimeError("private")))
    delivery.process(key)
    retry = url + "/" + str(key) + "/retry"
    for who in (customer, reviewer):
        assert client.get(url, headers=who).status_code == 403
        assert client.post(retry, headers=who).status_code == 403
    page = client.get(url + "?state=FAILED", headers=admin).json()
    assert page["items"][0]["failure"] == "HANDLER_ERROR" and "private" not in str(page)
    assert page["counts"] == {"FAILED": 1}
    assert page["workers"][0]["healthy"]
    assert client.post(url + "/" + str(uuid4()) + "/retry", headers=admin).status_code == 404
    assert client.post(retry, headers=admin).status_code == 204
    assert client.post(retry, headers=admin).status_code == 409
    with SessionLocal.begin() as db:
        job = db.get(Delivery, key)
        assert job.attempts == 0 and job.retries == 1
        job.attempts = 3
    delivery.process(key)
    assert len([r for r in rows(client, admin) if r["event_type"] == "JOB_FAILED"]) == 2
    assert client.post(retry, headers=admin).status_code == 204
    sender = Mock(return_value=True)
    monkeypatch.setattr(delivery, "dispatch", sender)
    delivery.process(key)
    delivery.process(key)
    assert sender.call_count == 1 and sender.call_args.args[0].event_id == key
    assert client.post(retry, headers=admin).status_code == 409
    assert client.get(url, headers=admin).json()["counts"] == {"DELIVERED": 1}


def test_concurrent_retry(test_db, client, admin):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL")
    with SessionLocal.begin() as db:
        job = Delivery(kind="transfer.held", subject_id=uuid4(), state="FAILED", attempts=4)
        db.add(job)

    def retry(_):
        return client.post(url + "/" + str(job.event_id) + "/retry", headers=admin).status_code

    with ThreadPoolExecutor(10) as pool:
        results = list(pool.map(retry, range(10)))
    assert results.count(204) == 1 and results.count(409) == 9
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.event_type == "RETRY_DELIVERY")
            )
            == 1
        )
