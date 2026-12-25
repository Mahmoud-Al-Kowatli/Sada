from uuid import UUID

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models import UserRole
from app.models.identity import Grant
from app.models.notifications import Notification as N
from app.shared.domain.exceptions import DomainError


def visible(uid: UUID) -> ColumnElement[bool]:
    permissions = (
        select(Grant.permission)
        .join(UserRole, Grant.role_id == UserRole.role_id)
        .where(UserRole.user_id == uid)
    )
    return (N.recipient_id == uid) & or_(N.permission.is_(None), N.permission.in_(permissions))


def one(db: Session, uid: UUID, key: UUID) -> N:
    item = db.scalar(select(N).where(visible(uid), N.notification_id == key))
    if item is None:
        raise DomainError("NOT_FOUND", "الإشعار غير موجود")
    return item


def page(
    db: Session, uid: UUID, limit: int, cursor: UUID | None, category: str | None, unread: bool
) -> dict[str, object]:
    query = select(N).where(visible(uid))
    if category:
        query = query.where(N.category == category)
    if unread:
        query = query.where(N.read_at.is_(None))
    if cursor:
        before = one(db, uid, cursor)
        query = query.where(tuple_(N.created_at, N.notification_id) < tuple_(before.created_at, cursor))
    rows = db.scalars(query.order_by(N.created_at.desc(), N.notification_id.desc()).limit(limit + 1)).all()
    return {
        "items": rows[:limit],
        "next_cursor": rows[limit - 1].notification_id if len(rows) > limit else None,
    }


def unread_count(db: Session, uid: UUID) -> int:
    return int(db.scalar(select(func.count()).select_from(N).where(visible(uid), N.read_at.is_(None))) or 0)


def version(db: Session, uid: UUID) -> str:
    row = db.execute(select(func.max(N.updated_at), func.count()).where(visible(uid))).one()
    return f"{row[0]}/{row[1]}"
