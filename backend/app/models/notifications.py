import datetime as dt
from uuid import UUID

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Notification(Base):
    __tablename__ = "notification"
    notification_id: Mapped[UUID] = mapped_column(primary_key=True)
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("user.user_id"))
    event_id: Mapped[UUID]
    event_type: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(16))
    resource_type: Mapped[str] = mapped_column(String(16))
    resource_id: Mapped[UUID]
    permission: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[dict[str, str]] = mapped_column(JSON)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("recipient_id", "event_id", name="uq_notice_event"),
        CheckConstraint("category IN ('financial','support','security','system')", name="ck_notice_category"),
        CheckConstraint("priority IN ('normal','important','urgent')", name="ck_notice_priority"),
        CheckConstraint(
            "resource_type IN ('transfer','account','ticket','profile','case','calls','reconciliation','delivery','assessment')",
            name="ck_notice_resource",
        ),
        Index("ix_notice_time", "recipient_id", "created_at", "notification_id"),
        Index(
            "ix_notice_unread",
            "recipient_id",
            "created_at",
            "notification_id",
            postgresql_where=text("read_at IS NULL"),
            sqlite_where=text("read_at IS NULL"),
        ),
    )
