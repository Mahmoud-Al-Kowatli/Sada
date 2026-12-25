import datetime as dt
import hmac
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AudioAssessment, AudioFile, Delivery, ReviewCase
from app.services import delivery
from tests.integration.test_banking_workflows import submit, transfer


def test_worker_retry_and_repeat_delivery(client, customer, reviewer, monkeypatch, fake_ai):
    monkeypatch.setattr(get_settings(), "queue_assessments", True)
    fake_ai(status="UNAVAILABLE")
    ticket = submit(client, customer, "RAISE_LIMIT", requested_limit="23000").json()
    assert ticket["assessment_status"] == "PENDING"
    assert not client.get("/api/v1/cases/submitted", headers=reviewer).json()
    with SessionLocal() as db:
        key = db.scalar(select(Delivery.event_id))
    delivery.process(key)
    with SessionLocal.begin() as db:
        event = db.get(Delivery, key)
        assert event.attempts == 1 and event.state == "PENDING"
        event.due_at = dt.datetime.now(dt.timezone.utc)
    fake_ai(score=0.94)
    delivery.process(key)
    delivery.process(key)
    with SessionLocal() as db:
        assert db.get(Delivery, key).state == "DELIVERED"
        assert db.scalar(select(func.count()).select_from(AudioAssessment)) == 1
        assert db.scalar(select(func.count()).select_from(ReviewCase)) == 1
    assert client.get("/api/v1/tickets", headers=customer).json()[0]["status"] == "PENDING_REVIEW"


def test_expiry_blocks_playback_and_purges_file(client, customer, reviewer, fake_ai):
    fake_ai(score=0.95)
    submit(client, customer, "RAISE_LIMIT", requested_limit="23000")
    with SessionLocal.begin() as db:
        audio = db.scalar(select(AudioFile))
        audio.retention_expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
        path = Path(audio.storage_reference)
        case = db.scalar(select(ReviewCase.case_id))
    assert client.get(f"/api/v1/cases/{case}/audio", headers=reviewer).status_code == 404
    assert path.exists()
    delivery.expire_evidence()
    assert not path.exists()


def test_simulator_authenticates_and_deduplicates(client, admin, customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_secret", "test-key")
    url = "/api/v1/simulator/events"
    body = json.dumps({"event_id": str(uuid4()), "subject_id": str(uuid4()), "kind": "case.opened"}).encode()
    signature = hmac.digest(b"test-key", body, "sha256").hex()
    headers = {"X-Sada-Signature": signature}
    assert client.post(url, content=body + b" ", headers=headers).status_code == 403
    for _ in range(2):
        assert client.post(url, content=body, headers=headers).status_code == 204
    assert client.get("/api/v1/admin/receipts", headers=customer).status_code == 403
    assert len(client.get("/api/v1/admin/receipts", headers=admin).json()) == 1


def test_webhook_three_retries(client, customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "webhook_url", "http://example.invalid")
    monkeypatch.setattr(delivery, "dispatch", lambda event: False)
    transfer(client, customer, 5000)
    with SessionLocal() as db:
        events = {e.kind: e.event_id for e in db.scalars(select(Delivery))}
        assert set(events) == {"transfer.held", "case.opened"}
    key = events["transfer.held"]
    for attempt in range(1, 5):
        delivery.process(key)
        with SessionLocal.begin() as db:
            row = db.get(Delivery, key)
            assert row.attempts == attempt
            assert row.state == ("FAILED" if attempt == 4 else "PENDING")
            row.due_at = dt.datetime.now(dt.timezone.utc)
