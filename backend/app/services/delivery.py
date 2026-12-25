"""PostgreSQL owns work and retries. Redis schedules opaque IDs, never voice data."""

import datetime as dt
import hmac
import json
from uuid import UUID, uuid5

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.middleware import log_event
from app.models import AudioAssessment, AudioFile, Delivery, SupportTicket
from app.modules.notifications.application import dispatch as inbox
from app.modules.support.application import commands as tickets
from app.services import ai_client
from app.shared.infrastructure.unit_of_work import unit_of_work

QUEUE = "sada:deliveries"


def dispatch(event):
    settings = get_settings()
    if not settings.webhook_url or not settings.webhook_secret:
        return False
    body = json.dumps(
        {"event_id": str(event.event_id), "kind": event.kind, "subject_id": str(event.subject_id)},
        sort_keys=True,
    ).encode()
    signature = hmac.digest(settings.webhook_secret.encode(), body, "sha256").hex()
    try:
        response = httpx.post(
            settings.webhook_url,
            content=body,
            timeout=4,
            headers={"Content-Type": "application/json", "X-Sada-Signature": signature},
        )
        return response.is_success
    except httpx.HTTPError:
        return False


def assess(db, event):
    result = db.get(AudioAssessment, event.subject_id, with_for_update=True)
    if not result or result.status != "PENDING":
        return True
    audio = db.get(AudioFile, result.audio_id)
    ticket = db.get(SupportTicket, audio.ticket_id)
    try:
        if audio.review_copy_status != "RETAINED" or (
            audio.retention_expires_at
            and audio.retention_expires_at.replace(tzinfo=dt.timezone.utc) <= dt.datetime.now(dt.timezone.utc)
        ):
            raise FileNotFoundError()
        data = tickets.read_review_copy(audio.storage_reference)
        ai = ai_client.assess_audio(data, "confirmation." + audio.file_format, ticket.reference)
    except (InvalidToken, OSError):
        ai = ai_client.AiAssessment("UNAVAILABLE", None, None, "UNKNOWN", "n/a", 0)
    if ai.status == "UNAVAILABLE" and event.attempts < 4:
        return False
    tickets.finish_assessment(db, ticket, result, ai)
    return True


def process(event_id: UUID):
    with SessionLocal() as db, unit_of_work(db):
        now = dt.datetime.now(dt.timezone.utc)
        event = db.scalar(
            select(Delivery)
            .where(Delivery.event_id == event_id, Delivery.state == "PENDING", Delivery.due_at <= now)
            .with_for_update(skip_locked=True)
        )
        if not event:
            return
        event.attempts += 1
        success = False
        reason = "SCORER_UNAVAILABLE" if event.kind == "assess" else "WEBHOOK_UNAVAILABLE"
        try:
            with db.begin_nested():
                success = assess(db, event) if event.kind == "assess" else dispatch(event)
        except Exception as exc:
            # The savepoint rolls back partial assessment data. Never persist payloads or exception text.
            reason = "HANDLER_ERROR"
            log_event("job_exception", kind=event.kind, reason=type(exc).__name__)
        event.updated_at = dt.datetime.now(dt.UTC)
        event.failure = None if success else reason
        if success:
            event.state = "DELIVERED"
        elif event.attempts >= 4:
            event.state = "FAILED"
            inbox.broadcast(
                db, "JOB_FAILED", event.event_id, source=uuid5(event.event_id, str(event.retries))
            )
        else:
            event.due_at = event.updated_at + dt.timedelta(seconds=2**event.attempts)
        log_event("job_attempt", kind=event.kind, state=event.state, attempt=event.attempts)


def due_ids():
    with SessionLocal() as db:
        return list(
            db.scalars(
                select(Delivery.event_id)
                .where(Delivery.state == "PENDING", Delivery.due_at <= dt.datetime.now(dt.UTC))
                .order_by(Delivery.due_at, Delivery.event_id)
                .with_for_update(skip_locked=True)
                .limit(100)
            )
        )


def refill(redis):
    due = due_ids()
    if due:
        redis.sadd(QUEUE, *(str(key) for key in due))


def expire_evidence():
    with SessionLocal() as db, unit_of_work(db):
        now = dt.datetime.now(dt.timezone.utc)
        for audio in db.scalars(
            select(AudioFile)
            .where(AudioFile.review_copy_status == "RETAINED", AudioFile.retention_expires_at <= now)
            .limit(100)
            .with_for_update(skip_locked=True)
        ):
            db.info.setdefault("evidence_on_commit", []).append(audio.storage_reference)
            audio.review_copy_status = "DELETED"
            audio.deleted_at = now
