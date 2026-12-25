"""Server-managed LiveKit room access and health. Only a joined agent sees scores."""

import datetime as dt
from uuid import UUID

import jwt
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import User
from app.models.media import Room
from app.modules.notifications.application.dispatch import broadcast
from app.services.audit import append_audit
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def active(room: Room) -> bool:
    return (
        not room.ended
        and room.customer_until.replace(tzinfo=dt.UTC) > now()
        and (not room.agent_until or room.agent_until.replace(tzinfo=dt.UTC) > now())
    )


def name(key: UUID) -> str:
    return "sada-" + key.hex


def access(key: UUID, role: str) -> dict[str, object]:
    cfg = get_settings()
    assert cfg.media_key and cfg.media_secret and cfg.media_url
    monitor = role == "monitor"
    grant = {
        "roomJoin": True,
        "room": name(key),
        "canPublish": not monitor,
        "canSubscribe": True,
        "canPublishData": False,
        "hidden": monitor,
        "canPublishSources": [] if monitor else ["microphone"],
    }
    token = jwt.encode(
        {
            "iss": cfg.media_key,
            "sub": role,
            "nbf": now() - dt.timedelta(seconds=5),
            "exp": now() + dt.timedelta(seconds=60),
            "video": grant,
        },
        cfg.media_secret,
        algorithm="HS256",
    )
    return {"id": key, "url": cfg.media_url, "token": token}


def waiting(db: Session, uid: UUID) -> list[dict[str, object]]:
    return [
        {"id": key, "name": customer}
        for key, customer in db.execute(
            select(Room.room_id, User.full_name)
            .join(User, User.user_id == Room.customer)
            .where(
                Room.agent.is_(None), Room.customer != uid, Room.ended.is_(False), Room.customer_until > now()
            )
            .order_by(Room.customer_until, Room.room_id)
            .limit(100)
        )
    ]


def get(db: Session, key: UUID) -> Room:
    room = db.get(Room, key, with_for_update=True, populate_existing=True)
    if not room or not active(room):
        raise DomainError("NOT_FOUND", "انتهت المكالمة")
    return room


def join(db: Session, uid: UUID, key: UUID | None) -> dict[str, object]:
    with unit_of_work(db):
        db.execute(select(User.user_id).where(User.user_id == uid).with_for_update())
        calls = db.scalars(
            select(Room).where(or_(Room.customer == uid, Room.agent == uid), Room.ended.is_(False))
        )
        if any(active(r) for r in calls):
            raise DomainError("BUSY", "لديك مكالمة قائمة")
        until = now() + dt.timedelta(seconds=35)
        if key:
            room = get(db, key)
            if room.customer == uid or room.agent:
                raise DomainError("BUSY", "المكالمة غير متاحة")
            room.agent = uid
            room.agent_until = until
        else:
            room = Room(customer=uid, customer_until=until, ended=False)
            db.add(room)
            db.flush()
            broadcast(db, "CALL_WAITING", room.room_id, exclude=uid)
        append_audit(
            db,
            event_type="CLAIM_CALL" if key else "CONSENT_CALL",
            entity_type="SUPPORT_CALL",
            entity_id=room.room_id,
            actor_user_id=uid,
        )
        return access(room.room_id, "agent" if key else "customer")


def signal(db: Session, uid: UUID, key: UUID, end: bool) -> dict[str, object]:
    with unit_of_work(db):
        room = get(db, key)
        if uid not in (room.customer, room.agent):
            raise DomainError("NOT_FOUND", "المكالمة غير متاحة")
        if end:
            room.ended = True
            room.score = None
            append_audit(
                db, event_type="END_CALL", entity_type="SUPPORT_CALL", entity_id=key, actor_user_id=uid
            )
        until = now() + dt.timedelta(seconds=35)
        if room.customer == uid:
            room.customer_until = until
        else:
            room.agent_until = until
        score = None
        if room.agent == uid:
            score = room.score
            if not room.scored_at or room.scored_at.replace(tzinfo=dt.UTC) < now() - dt.timedelta(seconds=15):
                score = {"level": "unknown", "value": None, "model": "—", "status": "UNAVAILABLE"}
        return {"claimed": room.agent is not None, "score": score}
