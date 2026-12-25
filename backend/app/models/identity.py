import datetime as dt
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.entities import Role, _now, _uuid
from app.modules.identity.domain.access import GRANTS


class Permission(Base):
    __tablename__ = "permission"
    name: Mapped[str] = mapped_column(String(64), primary_key=True)


class Grant(Base):
    __tablename__ = "role_permission"
    role_id: Mapped[int] = mapped_column(ForeignKey("role.role_id"), primary_key=True)
    permission: Mapped[str] = mapped_column(ForeignKey("permission.name"), primary_key=True)


@event.listens_for(Permission.__table__, "after_create")
def seed_permissions(table, connection, **kwargs):
    connection.execute(
        table.insert(), [{"name": name} for name in sorted({p for group in GRANTS.values() for p in group})]
    )


@event.listens_for(Role, "after_insert")
def provision(mapper, connection, role):
    permissions = GRANTS.get(role.role_name)
    if permissions:
        connection.execute(
            Grant.__table__.insert(), [{"role_id": role.role_id, "permission": p} for p in permissions]
        )


class Device(Base):
    __tablename__ = "user_session"
    session_id: Mapped[UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.user_id"), index=True)
    version: Mapped[int]
    device: Mapped[str] = mapped_column(String(160))
    csrf_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    authenticated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class Refresh(Base):
    __tablename__ = "refresh_token"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(ForeignKey("user_session.session_id"), index=True)
    used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class Credentials(Base):
    __tablename__ = "credentials"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.user_id"), primary_key=True)
    verified: Mapped[bool] = mapped_column(default=False)
    totp_secret: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(default=False)
    last_step: Mapped[int | None]
    enrollment_expires: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class EmailChallenge(Base):
    __tablename__ = "email_challenge"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("user.user_id"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    version: Mapped[int]
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class SecurityEvent(Base):
    __tablename__ = "security_event"
    event_id: Mapped[UUID] = mapped_column(primary_key=True, default=_uuid)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("user.user_id"))
    event: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    __table_args__ = (Index("ix_security_events", "user_id", "created_at"),)
