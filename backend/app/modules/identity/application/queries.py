from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User, UserRole
from app.models.identity import Credentials, Device, Grant
from app.modules.identity.application.sessions import now
from app.schemas import UserOut


def grants(db: Session, uid: UUID) -> list[str]:
    return sorted(
        set(
            db.scalars(
                select(Grant.permission)
                .join(UserRole, Grant.role_id == UserRole.role_id)
                .where(UserRole.user_id == uid)
            )
        )
    )


def profile(db: Session, user: User) -> UserOut:
    cred = db.get(Credentials, user.user_id)
    return UserOut(
        user_id=user.user_id,
        contact_phone=user.contact_phone,
        full_name=user.full_name,
        email=user.email,
        status=user.status,
        roles=user.role_names(),
        created_at=user.created_at,
        email_verified=bool(cred and cred.verified),
        mfa_enabled=bool(cred and cred.enabled),
        permissions=grants(db, user.user_id),
    )


def devices(db: Session, user: User, current: UUID) -> list[dict[str, object]]:
    return [
        {
            "session_id": s.session_id,
            "device": s.device,
            "created_at": s.created_at,
            "expires_at": s.expires_at,
            "current": s.session_id == current,
        }
        for s in db.scalars(
            select(Device)
            .where(
                Device.user_id == user.user_id,
                Device.version == user.session_version,
                Device.revoked_at.is_(None),
                Device.expires_at > now(),
            )
            .order_by(Device.created_at.desc())
        )
    ]
