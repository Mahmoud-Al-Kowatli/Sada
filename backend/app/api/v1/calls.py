"""Single-process demo signaling. Audio between peers is independent of scoring."""

import io
import time
import wave
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import current_user, require_permission
from app.core.config import get_settings
from app.core.db import get_db
from app.models import User
from app.modules.notifications.application import dispatch as inbox
from app.services import ai_client, settings_store
from app.services.audit import append_audit
from app.shared.infrastructure.unit_of_work import unit_of_work


def direct_only():
    if get_settings().media_url:
        raise HTTPException(404)


router = APIRouter(prefix="/calls", tags=["support calls"], dependencies=[Depends(direct_only)])
customer = require_permission("calls.start")
staff = require_permission("calls.answer")


class Signal(BaseModel):
    sdp: str = Field(min_length=20, max_length=32768)


class Offer(Signal):
    consent: bool


@dataclass
class Call:
    customer: UUID
    name: str
    offer: str
    agent: UUID | None = None
    answer: str | None = None
    customer_seen: float = field(default_factory=time.monotonic)
    agent_seen: float = field(default_factory=time.monotonic)
    score: dict | None = None
    last_sample: float = 0.0
    busy: bool = False


# All state mutations happen on the event loop. Expired signaling is discarded.
calls: dict[UUID, Call] = {}


def prune():
    now = time.monotonic()
    for key, c in list(calls.items()):
        if now - c.customer_seen > 30 or (c.agent and now - c.agent_seen > 30):
            del calls[key]


def participant(key, user):
    prune()
    call = calls.get(key)
    if not call or user.user_id not in (call.customer, call.agent):
        raise HTTPException(404, {"code": "CALL_ENDED", "message": "انتهت المكالمة"})
    return call


def record(db, key, user, event):
    with unit_of_work(db):
        if event == "CONSENT_CALL":
            inbox.broadcast(db, "CALL_WAITING", key, exclude=user.user_id)
        append_audit(
            db, event_type=event, entity_type="SUPPORT_CALL", entity_id=key, actor_user_id=user.user_id
        )


@router.get("", response_model=list[out.WaitingOut])
async def waiting(user: User = Depends(staff)):
    prune()
    return [
        {"id": key, "name": call.name}
        for key, call in calls.items()
        if call.agent is None and call.customer != user.user_id
    ]


@router.post("", response_model=out.CallOut)
async def start(body: Offer, user: User = Depends(customer), db: Session = Depends(get_db)):
    prune()
    if not body.consent:
        raise HTTPException(422)
    if any(user.user_id in (c.customer, c.agent) for c in calls.values()):
        raise HTTPException(409, {"code": "BUSY", "message": "لديك مكالمة قائمة"})
    key = uuid4()
    record(db, key, user, "CONSENT_CALL")
    calls[key] = Call(user.user_id, user.full_name, body.sdp)
    return {"id": key}


@router.post("/{key}/claim", response_model=out.SignalOut)
async def claim(key: UUID, user: User = Depends(staff), db: Session = Depends(get_db)):
    prune()
    c = calls.get(key)
    if not c or c.agent or any(user.user_id in (r.customer, r.agent) for r in calls.values()):
        raise HTTPException(409, {"code": "BUSY", "message": "المكالمة غير متاحة"})
    record(db, key, user, "CLAIM_CALL")
    c.agent = user.user_id
    c.agent_seen = time.monotonic()
    return {"sdp": c.offer}


@router.post("/{key}/answer", status_code=204)
async def answer(key: UUID, body: Signal, user: User = Depends(staff)):
    call = participant(key, user)
    if call.agent != user.user_id or call.answer:
        raise HTTPException(409)
    call.answer = body.sdp
    call.offer = ""


@router.get("/{key}", response_model=out.SignalOut | out.StatusOut)
async def status(key: UUID, user: User = Depends(current_user)):
    call = participant(key, user)
    if user.user_id == call.customer:
        call.customer_seen = time.monotonic()
        return {"sdp": call.answer}
    call.agent_seen = time.monotonic()
    if call.score and time.monotonic() - call.last_sample > 15:
        return {"score": {"level": "unknown", "value": None, "model": "—", "status": "UNAVAILABLE"}}
    return {"score": call.score}


@router.delete("/{key}", status_code=204)
async def end(key: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    participant(key, user)
    del calls[key]
    record(db, key, user, "END_CALL")


@router.post(
    "/{key}/sample",
    status_code=204,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def sample(key: UUID, request: Request, user: User = Depends(customer), db: Session = Depends(get_db)):
    call = participant(key, user)
    if call.customer != user.user_id or not call.answer:
        raise HTTPException(403)
    if call.busy or time.monotonic() - call.last_sample < 3:
        raise HTTPException(429)
    # Four seconds of little-endian 16 kHz mono PCM, forwarded in memory only.
    call.busy = True
    try:
        pcm = bytearray()
        async for part in request.stream():
            if len(pcm) + len(part) > 128000:
                raise HTTPException(413)
            pcm.extend(part)
        if len(pcm) != 128000:
            raise HTTPException(422)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, 16000, 0, "NONE", "NONE"))
            out.writeframes(pcm)
        call.last_sample = time.monotonic()
        low = settings_store.get_decimal(db, "risk.audio_threshold")
        high = settings_store.get_decimal(db, "risk.audio_alert_threshold")
        db.rollback()
        result = await run_in_threadpool(ai_client.assess_audio, buf.getvalue(), "window.wav", str(key))
        value = result.spoof_score
        level = (
            "unknown" if value is None else "high" if value >= high else "medium" if value >= low else "low"
        )
        call.score = {
            "level": level,
            "value": float(value) if value is not None else None,
            "model": result.model_version,
            "status": result.status,
        }
    finally:
        call.busy = False
