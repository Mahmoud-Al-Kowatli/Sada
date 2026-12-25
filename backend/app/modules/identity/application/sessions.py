import datetime as dt
import hashlib
import secrets
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models import OtpChallenge, User
from app.models.identity import Credentials, Device, Refresh, SecurityEvent
from app.modules.notifications.application import dispatch as inbox
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def unauthorized() -> DomainError:
    return DomainError("UNAUTHORIZED", "الجلسة غير صالحة")


def active(device: Device, user: User) -> bool:
    return (
        device.user_id == user.user_id
        and device.revoked_at is None
        and device.version == user.session_version
        and user.status == "ACTIVE"
        and device.expires_at.replace(tzinfo=dt.UTC) > now()
    )


def check_csrf(device: Device, value: str | None) -> None:
    if not device.csrf_hash or not value or not secrets.compare_digest(device.csrf_hash, digest(value)):
        raise DomainError("FORBIDDEN", "تعذر التحقق من مصدر الطلب")


@dataclass(frozen=True)
class Tokens:
    access: str = field(repr=False)
    refresh: str = field(repr=False)
    csrf: str | None = field(repr=False)
    roles: list[str]


def tokens(db: Session, device: Device, user: User, csrf: str | None) -> Tokens:
    secret = secrets.token_urlsafe(48)
    db.add(Refresh(digest=digest(secret), session_id=device.session_id))
    access = create_access_token(
        user.user_id, user.role_names(), user.session_version, session_id=device.session_id
    )
    return Tokens(access, secret, csrf, user.role_names())


def issue(db: Session, user: User, agent: str, browser: bool) -> Tokens:
    csrf = secrets.token_urlsafe(32) if browser else None
    device = Device(
        user_id=user.user_id,
        version=user.session_version,
        device=agent[:160],
        csrf_hash=digest(csrf) if csrf else None,
        expires_at=now() + dt.timedelta(days=get_settings().session_days),
    )
    db.add(device)
    db.flush()
    inbox.notify(db, user.user_id, "SIGNED_IN", user.user_id, source=device.session_id)
    return tokens(db, device, user, csrf)


def rotate(db: Session, secret: str, browser: bool, csrf: str | None) -> Tokens:
    with unit_of_work(db):
        row = db.get(Refresh, digest(secret), with_for_update=True, populate_existing=True)
        if not row:
            raise unauthorized()
        device = db.get(Device, row.session_id, with_for_update=True, populate_existing=True)
        if not device or browser != bool(device.csrf_hash):
            raise unauthorized()
        if browser:
            check_csrf(device, csrf)
        user = db.get(User, device.user_id)
        if not user or not active(device, user):
            raise unauthorized()
        if not row.used_at:
            row.used_at = now()
            return tokens(db, device, user, csrf if browser else None)
        device.revoked_at = now()
        inbox.notify(db, user.user_id, "REFRESH_REUSE", user.user_id, source=device.session_id)
        db.add(SecurityEvent(user_id=device.user_id, event="REFRESH_REUSE"))
    raise unauthorized()


def revoke_all(db: Session, user: User) -> None:
    user.session_version += 1
    inbox.notify(db, user.user_id, "SESSIONS_REVOKED", user.user_id, source=uuid4())
    db.execute(
        update(Credentials)
        .where(Credentials.user_id == user.user_id, Credentials.enabled.is_(False))
        .values(totp_secret=None, enrollment_expires=None, last_step=None)
    )
    db.execute(
        update(Device)
        .where(Device.user_id == user.user_id, Device.revoked_at.is_(None))
        .values(revoked_at=now())
    )
    db.execute(
        update(OtpChallenge)
        .where(OtpChallenge.user_id == user.user_id, OtpChallenge.status == "PENDING")
        .values(status="REVOKED")
    )


def revoke(db: Session, user: User, key: UUID | None) -> None:
    with unit_of_work(db):
        if key is None:
            db.refresh(user, with_for_update=True)
            revoke_all(db, user)
        else:
            device = db.get(Device, key, with_for_update=True)
            if not device or device.user_id != user.user_id:
                raise DomainError("NOT_FOUND", "الجلسة غير موجودة")
            device.revoked_at = now()
        db.add(SecurityEvent(user_id=user.user_id, event="LOGOUT" if key else "LOGOUT_ALL"))
