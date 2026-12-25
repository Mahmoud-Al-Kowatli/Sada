from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.db import get_db
from app.models import User
from app.modules.administration.application import jobs
from app.schemas import JobPage

router = APIRouter(prefix="/admin/jobs", tags=["operations"])


@router.get("", response_model=JobPage)
def overview(
    state: Literal["PENDING", "DELIVERED", "FAILED"] | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_permission("jobs.manage")),
    db: Session = Depends(get_db),
):
    return jobs.overview(db, state, limit, offset)


@router.post("/{event_id}/retry", status_code=204)
def retry(
    event_id: UUID,
    user: User = Depends(require_permission("jobs.manage", recent=True)),
    db: Session = Depends(get_db),
):
    jobs.retry(db, user.user_id, event_id)
