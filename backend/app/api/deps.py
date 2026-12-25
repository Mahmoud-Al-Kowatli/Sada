import datetime as dt
import uuid

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import decode_access_token
from app.models import User
from app.models.identity import Device
from app.modules.identity.application import queries, sessions
from app.shared.domain.exceptions import DomainError

bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    raw = creds.credentials if creds else request.cookies.get("sada_access")
    if not raw:
        raise sessions.unauthorized()
    try:
        payload = decode_access_token(raw)
        uid = uuid.UUID(payload["sub"])
        sid = uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, AttributeError) as exc:
        raise sessions.unauthorized() from exc
    device = db.get(Device, sid)
    user = db.get(User, uid)
    if (
        not device
        or not user
        or not sessions.active(device, user)
        or payload.get("ver") != user.session_version
        or bool(device.csrf_hash) != (creds is None)
    ):
        raise sessions.unauthorized()
    if not creds and request.method not in ("GET", "OPTIONS", "HEAD"):
        sessions.check_csrf(device, request.headers.get("X-CSRF-Token"))
    request.state.device = device
    return user


def require_permission(permission: str, *, recent: bool = False, conceal: bool = False):
    def dependency(
        request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
    ) -> User:
        if permission not in queries.grants(db, user.user_id):
            if conceal:
                raise DomainError("ACCOUNT_NOT_FOUND", "الحساب غير موجود")
            raise DomainError("FORBIDDEN", "لا تملك صلاحية لهذا الإجراء")
        if recent and request.state.device.authenticated_at.replace(
            tzinfo=dt.UTC
        ) < sessions.now() - dt.timedelta(minutes=get_settings().reauth_minutes):
            raise DomainError("REAUTH_REQUIRED", "أعد تأكيد هويتك من الملف الشخصي ثم حاول مجدداً")
        return user

    return dependency
