"""Score only four-second windows from the consenting customer's microphone."""

import datetime as dt
import io
import wave
from uuid import UUID

from sqlalchemy import or_, select

from app.core.db import SessionLocal
from app.models.media import Room
from app.modules.support.application.rooms import active, now
from app.services import ai_client, settings_store
from app.shared.infrastructure.unit_of_work import unit_of_work

WINDOW = 4 * 16000 * 2


def leases(worker: UUID) -> tuple[set[UUID], set[UUID]]:
    # Row locks are held only for the lease update, never across a media connection.
    watching: set[UUID] = set()
    closing: set[UUID] = set()
    with SessionLocal() as db, unit_of_work(db):
        query = (
            select(Room)
            .where(or_(Room.monitor == worker, Room.lease_until.is_(None), Room.lease_until <= now()))
            # A heartbeat can briefly lock a monitored room. Skipping it would
            # tear down the microphone subscription and lose a partial window.
            .order_by(Room.room_id)
            .with_for_update()
        )
        for room in db.scalars(query):
            if not active(room):
                closing.add(room.room_id)
                room.ended = True
                room.score = None
            elif room.agent:
                watching.add(room.room_id)
            else:
                continue
            room.monitor = worker
            room.lease_until = now() + dt.timedelta(seconds=15)
    return watching, closing


def retire(key: UUID, worker: UUID) -> None:
    with SessionLocal() as db, unit_of_work(db):
        room = db.get(Room, key, with_for_update=True)
        if room and room.monitor == worker and room.ended:
            db.delete(room)


def owns(room: Room | None, worker: UUID) -> bool:
    return bool(
        room
        and room.monitor == worker
        and room.lease_until
        and room.lease_until.replace(tzinfo=dt.UTC) > now()
        and active(room)
    )


def score(key: UUID, worker: UUID, pcm: bytes) -> None:
    if len(pcm) != WINDOW:
        raise ValueError("Expected four seconds")
    with SessionLocal() as db:
        if not owns(db.get(Room, key), worker):
            return
        low = settings_store.get_decimal(db, "risk.audio_threshold")
        high = settings_store.get_decimal(db, "risk.audio_alert_threshold")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        out.writeframes(pcm)
    result = ai_client.assess_audio(buf.getvalue(), "window.wav", str(key))
    value = result.spoof_score
    level = "unknown" if value is None else "high" if value >= high else "medium" if value >= low else "low"
    with SessionLocal() as db, unit_of_work(db):
        room = db.get(Room, key, with_for_update=True)
        if room and owns(room, worker):
            room.score = {
                "status": result.status,
                "model": result.model_version,
                "value": float(value) if value is not None else None,
                "level": level,
            }
            room.scored_at = now()
