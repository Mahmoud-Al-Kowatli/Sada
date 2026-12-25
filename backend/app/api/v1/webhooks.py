"""Development institution simulator. Verify the exact incoming bytes before parsing."""

import hmac
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.db import get_db
from app.models import Receipt, User
from app.shared.infrastructure.unit_of_work import unit_of_work

router = APIRouter(tags=["institution"])


class Event(BaseModel):
    event_id: UUID
    kind: Literal["case.opened", "case.decided", "transfer.held"]
    subject_id: UUID


@router.post("/simulator/events", status_code=204)
async def receive(request: Request, x_sada_signature: str = Header(""), db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.environment == "production" or not settings.webhook_secret:
        raise HTTPException(404)
    raw = await request.body()
    expected = hmac.digest(settings.webhook_secret.encode(), raw, "sha256").hex()
    if not hmac.compare_digest(expected.encode(), x_sada_signature.encode()):
        raise HTTPException(403)
    try:
        event = Event.model_validate_json(raw)
    except ValidationError as exc:
        raise HTTPException(422) from exc
    try:
        with unit_of_work(db):
            db.add(Receipt(**event.model_dump()))
    except IntegrityError:
        previous = db.get(Receipt, event.event_id)
        if previous is None or previous.kind != event.kind or previous.subject_id != event.subject_id:
            raise HTTPException(409) from None


@router.get("/admin/receipts", response_model=list[out.WebhookOut])
def receipts(user: User = Depends(require_permission("security.view")), db: Session = Depends(get_db)):
    return list(db.scalars(select(Receipt).order_by(Receipt.received_at.desc()).limit(100)))
