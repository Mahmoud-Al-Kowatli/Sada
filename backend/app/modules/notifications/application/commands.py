import datetime as dt
from uuid import UUID

from sqlalchemy import func, tuple_, update
from sqlalchemy.orm import Session

from app.models.notifications import Notification as N
from app.modules.notifications.application.queries import one, visible
from app.modules.notifications.infrastructure.repository import changed
from app.shared.infrastructure.unit_of_work import unit_of_work


def mark(db: Session, uid: UUID, key: UUID, read: bool) -> None:
    with unit_of_work(db):
        one(db, uid, key)
        now = dt.datetime.now(dt.UTC)
        stmt = (
            update(N)
            .where(
                visible(uid),
                N.notification_id == key,
                N.read_at.is_(None) if read else N.read_at.is_not(None),
            )
            .values(read_at=func.coalesce(N.read_at, now) if read else None, updated_at=now)
            .execution_options(synchronize_session=False)
        )
        db.execute(stmt)
        changed(db, uid)


def mark_all(db: Session, uid: UUID, through: UUID | None) -> None:
    with unit_of_work(db):
        now = dt.datetime.now(dt.UTC)
        stmt = update(N).where(visible(uid), N.read_at.is_(None), N.created_at <= now)
        if through:
            last = one(db, uid, through)
            stmt = stmt.where(tuple_(N.created_at, N.notification_id) <= tuple_(last.created_at, through))
        db.execute(stmt.values(read_at=now, updated_at=now).execution_options(synchronize_session=False))
        changed(db, uid)
