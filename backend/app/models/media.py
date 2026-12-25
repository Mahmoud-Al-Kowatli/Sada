import datetime as dt
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.entities import _uuid


class Room(Base):
    """Ephemeral membership and score only. Voice never enters the database."""

    __tablename__ = "support_room"
    room_id: Mapped[UUID] = mapped_column(primary_key=True, default=_uuid)
    customer: Mapped[UUID] = mapped_column(ForeignKey("user.user_id"), index=True)
    agent: Mapped[UUID | None] = mapped_column(ForeignKey("user.user_id"), index=True)
    customer_until: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    agent_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    ended: Mapped[bool]
    monitor: Mapped[UUID | None]
    lease_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    scored_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    score: Mapped[dict[str, object] | None] = mapped_column(JSON)
