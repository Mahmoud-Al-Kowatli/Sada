"""PostgreSQL owns work and retries. Redis schedules opaque IDs, never voice data."""

import datetime as dt
import hmac
import json
from uuid import UUID

import httpx
from cryptography.fernet import InvalidToken
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AudioAssessment, AudioFile, Delivery, SupportTicket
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
        success = assess(db, event) if event.kind == "assess" else dispatch(event)
        if success:
            event.state = "DELIVERED"
        elif event.attempts >= 4:
            event.state = "FAILED"
        else:
            event.due_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=2**event.attempts)


def refill(redis):
    with SessionLocal() as db:
        due = db.scalars(
            select(Delivery.event_id)
            .where(Delivery.state == "PENDING", Delivery.due_at <= dt.datetime.now(dt.timezone.utc))
            .order_by(Delivery.due_at)
            .limit(100)
        ).all()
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
