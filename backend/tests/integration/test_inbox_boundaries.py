"""Notification event boundaries and failure paths."""

import asyncio
from contextlib import nullcontext
from decimal import Decimal
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from fastapi import Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select

from app.api.v1 import notifications
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import BankAccount, Delivery
from app.modules.ledger.application import posting
from app.modules.notifications.infrastructure import stream
from app.services import ai_client, delivery
from tests.integration.test_inbox_statements import rows


def test_authenticated_stream_revocation(client, customer, monkeypatch):
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=customer["Authorization"].split()[1])
    r = Request({"type": "http", "method": "GET", "headers": []})

    async def ticks(_):
        yield None
        yield None

    monkeypatch.setattr(stream, "ticks", ticks)

    async def run():
        response = notifications.stream(r, creds)
        gen = response.body_iterator
        assert "connected" in await anext(gen)
        with SessionLocal.begin() as db:
            db.merge(r.state.device).revoked_at = stream_time()
        assert "expired" in await anext(gen)
        with pytest.raises(StopAsyncIteration):
            await anext(gen)

    asyncio.run(run())


def stream_time():
    from app.modules.identity.application.sessions import now

    return now()


def test_webhook_unavailability_alerts_after_terminal_failure(client, admin, customer, monkeypatch):
    settings = get_settings()
    event = Delivery(event_id=uuid4(), kind="transfer.held", subject_id=uuid4(), attempts=3)
    with SessionLocal.begin() as db:
        db.add(event)
    assert not delivery.dispatch(event)
    monkeypatch.setattr(settings, "webhook_url", "https://local.invalid/webhook")
    monkeypatch.setattr(settings, "webhook_secret", "test-only")
    mock = Mock(return_value=httpx.Response(204))
    monkeypatch.setattr(httpx, "post", mock)
    assert delivery.dispatch(event)
    assert "X-Sada-Signature" in mock.call_args.kwargs["headers"]
    queue = Mock()
    delivery.refill(queue)
    queue.sadd.assert_called_once_with(delivery.QUEUE, str(event.event_id))
    mock.side_effect = httpx.ConnectError("offline")
    delivery.process(event.event_id)
    assert rows(client, admin)[0]["event_type"] == "JOB_FAILED"
    assert not rows(client, customer, "?category=system")


def test_safe_ai_adapter_fallback(monkeypatch):
    reply = Mock()
    reply.post.side_effect = [
        httpx.Response(500),
        httpx.Response(200, json={"status": "COMPLETED"}),
        httpx.Response(200, json={"status": "COMPLETED", "spoof_score": 0.5}),
    ]
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: nullcontext(reply))
    assert [ai_client.assess_audio(b"test", "test.wav", "ref").status for _ in range(3)] == [
        "UNAVAILABLE",
        "UNAVAILABLE",
        "COMPLETED",
    ]
    png = b"\x89PNG\r\n\x1a\n"

    def image(data):
        return nullcontext(httpx.Response(200, headers={"Content-Type": "image/png"}, content=data))

    mock = Mock(
        side_effect=[
            image(png),
            image(b"no"),
            image(png + b"a" * 2097152),
            nullcontext(httpx.Response(404)),
            httpx.TimeoutException("offline"),
        ]
    )
    monkeypatch.setattr(httpx, "stream", mock)
    assert [ai_client.heatmap(uuid4()) for _ in range(5)] == [png, None, None, None, None]


def test_invalid_postings_never_move_funds():
    with SessionLocal() as db:
        a, b = db.scalars(select(BankAccount)).all()
        big = Decimal("100000.00")
        initial = a.available_balance
        for fn, value in [
            (posting.hold_amount, Decimal("0")),
            (posting.hold_amount, big),
            (posting.release_hold, Decimal("-1")),
            (posting.release_hold, big),
        ]:
            with pytest.raises(posting.LedgerError):
                fn(db, a.account_id, value)
        for held in (True, False):
            with pytest.raises(posting.LedgerError):
                posting.post_transaction(
                    db,
                    transaction_type="TRANSFER",
                    from_frozen=held,
                    entries=[(a.account_id, "DEBIT", big), (b.account_id, "CREDIT", big)],
                )
        with pytest.raises(posting.LedgerError):
            posting.lock_accounts(db, uuid4())
        with pytest.raises(posting.LedgerError):
            posting.reverse_transaction(db, uuid4())
        assert initial == a.available_balance
