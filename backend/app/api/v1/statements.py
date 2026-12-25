import datetime as dt
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.db import get_db
from app.models import User
from app.modules.accounts.application import statements
from app.modules.accounts.infrastructure.export import export
from app.services.audit import append_audit
from app.shared.infrastructure.unit_of_work import unit_of_work

router = APIRouter(tags=["statements"])


@router.get(
    "/accounts/{account_id}/statement",
    response_model=out.StatementOut,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("application/pdf", "text/csv")
            }
        }
    },
)
def statement(
    account_id: UUID,
    response: Response,
    direction: Literal["incoming", "outgoing"] | None = None,
    preset: Literal["today", "week", "thirty", "month", "previous"] | None = None,
    locale: Literal["ar", "en"] = "en",
    start: dt.date | None = None,
    end: dt.date | None = None,
    format: Literal["json", "csv", "pdf"] = "json",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_permission("accounts.view")),
    db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "private, no-store"
    start, end = statements.period(preset, start, end)
    doc = statements.statement(
        db,
        user.user_id,
        account_id,
        start,
        end,
        limit if format == "json" else 10000,
        offset if format == "json" else 0,
        direction,
    )
    if format == "json":
        return doc
    if doc["count"] > 10000:
        raise HTTPException(422, {"code": "NARROW_PERIOD", "message": "اختر فترة أقصر"})
    reference = uuid4()
    document = export(doc, format, locale, user.full_name, str(reference))
    with unit_of_work(db):
        append_audit(
            db,
            event_type="EXPORT_STATEMENT",
            entity_type="BANK_ACCOUNT",
            entity_id=account_id,
            actor_user_id=user.user_id,
            details={
                "format": format,
                "reference": reference,
                "count": doc["count"],
                "start": start,
                "end": end,
            },
        )
    return Response(
        document,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="statement.{format}"',
        },
        media_type="text/csv" if format == "csv" else "application/pdf",
    )
