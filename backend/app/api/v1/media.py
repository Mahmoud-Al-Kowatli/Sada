from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import schemas
from app.api.deps import current_user, require_permission
from app.core.config import get_settings
from app.core.db import get_db
from app.models import User
from app.modules.support.application import rooms

router = APIRouter(prefix="/media", tags=["live support"])


class Consent(BaseModel):
    consent: bool


@router.get("/config", response_model=schemas.MediaConfig)
def config(user: User = Depends(current_user)):
    return {"enabled": bool(get_settings().media_url)}


def enabled(db: Session = Depends(get_db)):
    if not get_settings().media_url:
        raise HTTPException(404)
    return db


@router.get("/rooms", response_model=list[schemas.WaitingOut])
def waiting(user: User = Depends(require_permission("calls.answer")), db: Session = Depends(enabled)):
    return rooms.waiting(db, user.user_id)


@router.post("/rooms", response_model=schemas.RoomAccess)
def start(
    body: Consent, user: User = Depends(require_permission("calls.start")), db: Session = Depends(enabled)
):
    if not body.consent:
        raise HTTPException(422)
    return rooms.join(db, user.user_id, None)


@router.post("/rooms/{key}/claim", response_model=schemas.RoomAccess)
def claim(
    key: UUID, user: User = Depends(require_permission("calls.answer")), db: Session = Depends(enabled)
):
    return rooms.join(db, user.user_id, key)


@router.post("/rooms/{key}/heartbeat", response_model=schemas.RoomStatus)
def status(key: UUID, user: User = Depends(current_user), db: Session = Depends(enabled)):
    return rooms.signal(db, user.user_id, key, False)


@router.delete("/rooms/{key}", status_code=204)
def end(key: UUID, user: User = Depends(current_user), db: Session = Depends(enabled)):
    rooms.signal(db, user.user_id, key, True)
