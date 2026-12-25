"""Transfer verification codes.

The code is generated server-side, stored as an Argon2 hash with an expiry, and in
development the plain code is echoed back in the API response so the demo can proceed.
In production `otp_dev_echo` is false and the code goes through the configured SMS gateway."""

import datetime as dt
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models import OtpChallenge, User
from app.modules.identity.infrastructure.delivery import gateway
from app.modules.identity.infrastructure.limits import throttle
from app.shared.domain.exceptions import DomainError


def issue_otp(
    db: Session, user_id: uuid.UUID, purpose: str, *, binding: str
) -> tuple[OtpChallenge, str | None]:
    s = get_settings()
    throttle("otp", str(user_id), 12)
    code = f"{secrets.randbelow(10**6):06d}"
    challenge = OtpChallenge(
        user_id=user_id,
        purpose=purpose,
        challenge_hash=hash_password(f"{binding}:{code}"),
        expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=s.otp_ttl_seconds),
    )
    db.add(challenge)
    db.flush()
    if not s.otp_dev_echo:
        user = db.get(User, user_id)
        if not user or not user.contact_phone:
            raise DomainError("PHONE_REQUIRED", "أضف رقم هاتف معتمداً قبل التحويل")
        gateway().send("sms", user.contact_phone, purpose, code)
    return challenge, (code if s.otp_dev_echo else None)


def verify_otp(db: Session, user_id: uuid.UUID, otp_id: uuid.UUID, code: str, *, binding: str) -> bool:
    row = db.execute(
        select(OtpChallenge)
        .where(
            OtpChallenge.otp_id == otp_id, OtpChallenge.user_id == user_id, OtpChallenge.purpose == "TRANSFER"
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()
    if row is None or row.status != "PENDING":
        return False
    now = dt.datetime.now(dt.timezone.utc)
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=dt.timezone.utc)
    if exp < now:
        row.status = "EXPIRED"
        db.flush()
        return False
    if not verify_password(f"{binding}:{code}", row.challenge_hash):
        row.failed_attempts += 1
        if row.failed_attempts >= 5:
            row.status = "LOCKED"
        return False
    row.status = "USED"
    db.flush()
    return True
