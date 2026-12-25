import datetime as dt
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import insert as pg
from sqlalchemy.dialects.sqlite import insert as sqlite
from sqlalchemy.orm import Session

from app.models.notifications import Notification
from app.modules.notifications.domain.events import CATALOG, event_id


def changed(db: Session, uid: UUID) -> None:
    db.info.setdefault("inbox_changes", set()).add(uid)


def persist(db: Session, uid: UUID, kind: str, resource: UUID, source: UUID, data: dict[str, str]) -> None:
    policy = CATALOG[kind]
    now = dt.datetime.now(dt.UTC)
    insert = pg if db.get_bind().dialect.name == "postgresql" else sqlite
    stmt = insert(Notification).values(
        notification_id=uuid4(),
        recipient_id=uid,
        event_id=event_id(kind, source),
        category=policy.category,
        priority=policy.priority,
        event_type=kind,
        permission=policy.permission,
        resource_type=policy.resource,
        resource_id=resource,
        payload=data,
        created_at=now,
        updated_at=now,
    )
    if db.scalar(
        stmt.on_conflict_do_nothing(index_elements=["recipient_id", "event_id"]).returning(
            Notification.notification_id
        )
    ):
        changed(db, uid)
