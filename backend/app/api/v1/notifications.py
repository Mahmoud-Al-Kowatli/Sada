from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app import schemas
from app.api.deps import bearer, current_user
from app.core.db import SessionLocal, get_db
from app.models import User
from app.modules.notifications.application import commands, queries
from app.modules.notifications.infrastructure.stream import events

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=schemas.Inbox)
def inbox(
    limit: int = Query(20, ge=1, le=100),
    cursor: UUID | None = None,
    category: Literal["financial", "support", "security", "system"] | None = None,
    unread: bool = False,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return queries.page(db, user.user_id, limit, cursor, category, unread)


@router.get("/unread-count", response_model=schemas.Unread)
def count(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"count": queries.unread_count(db, user.user_id)}


@router.get(
    "/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
def stream(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer)):
    with SessionLocal() as db:
        uid = current_user(request, creds, db).user_id
        initial = queries.version(db, uid)

    def check() -> str:
        with SessionLocal() as session:
            current_user(request, creds, session)
            return queries.version(session, uid)

    return StreamingResponse(
        events(uid, check, initial), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@router.post("/read-all", status_code=204)
def read_all(through: UUID | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    commands.mark_all(db, user.user_id, through)


@router.get("/{id}", response_model=schemas.Notice)
def detail(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return queries.one(db, user.user_id, id)


@router.patch("/{id}/read", status_code=204)
def read(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    commands.mark(db, user.user_id, id, True)


@router.patch("/{id}/unread", status_code=204)
def unread(id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    commands.mark(db, user.user_id, id, False)
