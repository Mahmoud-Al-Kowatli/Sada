import base64
import datetime as dt
import hashlib
import secrets
import time
from decimal import Decimal
from uuid import uuid4

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.models import BankAccount, Role, User, UserRole
from app.models.identity import Credentials, Device, EmailChallenge, SecurityEvent
from app.modules.identity.application import sessions
from app.modules.identity.infrastructure.delivery import gateway
from app.modules.identity.infrastructure.limits import throttle
from app.modules.notifications.application import dispatch as inbox
from app.schemas import LoginIn, RegisterIn
from app.services.audit import append_audit
from app.services.settings_store import get_decimal
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


def register(db: Session, body: RegisterIn, agent: str, browser: bool) -> sessions.Tokens:
    name = body.full_name.strip()
    if len(name) < 3:
        raise DomainError("INVALID_NAME", "أدخل الاسم الكامل")
    email = body.email.lower()
    duplicate = DomainError("EMAIL_TAKEN", "البريد الإلكتروني مستخدم مسبقاً")
    try:
        with unit_of_work(db):
            if db.scalar(select(User.user_id).where(User.email == email)):
                raise duplicate
            user = User(full_name=name, email=email, password_hash=hash_password(body.password))
            db.add(user)
            db.flush()
            role = db.scalar(select(Role).where(Role.role_name == "CUSTOMER"))
            if role is None:
                role = Role(role_name="CUSTOMER")
                db.add(role)
                db.flush()
            db.add(UserRole(user_id=user.user_id, role_id=role.role_id))
            db.add(
                BankAccount(
                    customer_id=user.user_id,
                    account_number=f"1000{secrets.randbelow(10**8):08d}",
                    currency="SAR",
                    available_balance=Decimal(0 if get_settings().environment == "production" else 10000),
                    daily_limit=get_decimal(db, "account.default_daily_limit"),
                )
            )
            db.flush()
            db.refresh(user)
            append_audit(
                db,
                event_type="REGISTER",
                entity_type="USER",
                entity_id=user.user_id,
                actor_user_id=user.user_id,
            )
            return sessions.issue(db, user, agent, browser)
    except IntegrityError as exc:
        if db.scalar(select(User.user_id).where(User.email == email)):
            raise duplicate from exc
        raise


def cipher() -> Fernet:
    settings = get_settings()
    key = settings.totp_key or (settings.jwt_secret + ":totp")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def factor(cred: Credentials, code: str | None) -> None:
    if not cred.totp_secret or not code:
        raise DomainError("MFA_REQUIRED", "أدخل رمز تطبيق المصادقة")
    try:
        otp = pyotp.TOTP(cipher().decrypt(cred.totp_secret.encode()).decode())
    except InvalidToken as exc:
        raise DomainError("DELIVERY_UNAVAILABLE", "المصادقة غير متاحة") from exc
    step = int(time.time()) // 30
    for slot in (step, step - 1, step + 1):
        if slot > (cred.last_step or 0) and otp.verify(code, for_time=slot * 30):
            cred.last_step = slot
            return
    raise DomainError("MFA_REQUIRED", "الرمز غير صالح أو سبق استخدامه")


def login(db: Session, body: LoginIn, agent: str, browser: bool, client_ip: str) -> sessions.Tokens:
    email = body.email.lower()
    throttle("source", client_ip, 80)
    attempts = throttle("login", email, 12)
    if attempts > 3:
        time.sleep(min(1.0, 0.1 * (attempts - 3)))
    failure = DomainError("BAD_CREDENTIALS", "البريد أو كلمة المرور غير صحيحة")
    with unit_of_work(db):
        user = db.scalar(select(User).where(User.email == email).with_for_update())
        if user and verify_password(body.password, user.password_hash):
            if user.status != "ACTIVE":
                raise DomainError("USER_SUSPENDED", "الحساب موقوف")
            cred = db.get(Credentials, user.user_id, with_for_update=True)
            try:
                if cred and cred.enabled:
                    factor(cred, body.totp)
            except DomainError as exc:
                failure = exc
            else:
                append_audit(
                    db,
                    event_type="LOGIN",
                    entity_type="USER",
                    entity_id=user.user_id,
                    actor_user_id=user.user_id,
                )
                return sessions.issue(db, user, agent, browser)
        db.add(SecurityEvent(event="LOGIN_FAILED", user_id=user.user_id if user else None))
    raise failure


def verify_current(db: Session, user: User, password: str) -> None:
    throttle("reauth", str(user.user_id), 10)
    db.refresh(user, with_for_update=True)
    if not verify_password(password, user.password_hash):
        raise DomainError("CURRENT_PASSWORD", "كلمة المرور الحالية غير صحيحة")


def change_password(db: Session, user: User, current: str, new: str) -> None:
    with unit_of_work(db):
        verify_current(db, user, current)
        if current == new:
            raise DomainError("PASSWORD_REUSED", "اختر كلمة مرور مختلفة")
        user.password_hash = hash_password(new)
        sessions.revoke_all(db, user)
        inbox.notify(db, user.user_id, "PASSWORD_CHANGED", user.user_id, source=uuid4())
        append_audit(
            db,
            event_type="CHANGE_PASSWORD",
            entity_type="USER",
            entity_id=user.user_id,
            actor_user_id=user.user_id,
        )


def reauthenticate(db: Session, user: User, device: Device, password: str, code: str | None) -> None:
    with unit_of_work(db):
        verify_current(db, user, password)
        cred = db.get(Credentials, user.user_id, with_for_update=True)
        if cred and cred.enabled:
            factor(cred, code)
        device.authenticated_at = sessions.now()
        db.add(SecurityEvent(user_id=user.user_id, event="REAUTHENTICATED"))


def enroll(db: Session, user: User, password: str) -> dict[str, str]:
    with unit_of_work(db):
        verify_current(db, user, password)
        cred = db.get(Credentials, user.user_id, with_for_update=True)
        if cred is None:
            cred = Credentials(user_id=user.user_id)
            db.add(cred)
        if cred.enabled:
            raise DomainError("ALREADY_ENABLED", "المصادقة مفعّلة")
        secret = pyotp.random_base32()
        cred.totp_secret = cipher().encrypt(secret.encode()).decode()
        cred.enrollment_expires = sessions.now() + dt.timedelta(minutes=10)
        return {"uri": pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name="SADA")}


def toggle(db: Session, user: User, password: str, code: str, enable: bool) -> None:
    with unit_of_work(db):
        verify_current(db, user, password)
        cred = db.get(Credentials, user.user_id, with_for_update=True)
        if (
            not cred
            or cred.enabled == enable
            or (
                enable
                and (
                    not cred.enrollment_expires
                    or cred.enrollment_expires.replace(tzinfo=dt.UTC) <= sessions.now()
                )
            )
        ):
            raise DomainError("INVALID_ENROLLMENT", "طلب التفعيل غير صالح")
        factor(cred, code)
        inbox.notify(
            db, user.user_id, "MFA_ENABLED" if enable else "MFA_DISABLED", user.user_id, source=uuid4()
        )
        cred.enabled = enable
        cred.enrollment_expires = None
        if not enable:
            cred.totp_secret = None
            cred.last_step = None
        db.flush()
        sessions.revoke_all(db, user)
        db.add(SecurityEvent(user_id=user.user_id, event="MFA_ENABLED" if enable else "MFA_DISABLED"))


def request_email(db: Session, email: str, purpose: str) -> None:
    throttle("mail-" + purpose, email.lower(), 4, 900)
    with unit_of_work(db):
        user = db.scalar(select(User).where(User.email == email.lower()).with_for_update())
        if not user or user.status != "ACTIVE":
            return
        db.execute(
            update(EmailChallenge)
            .where(
                EmailChallenge.user_id == user.user_id,
                EmailChallenge.purpose == purpose,
                EmailChallenge.used_at.is_(None),
            )
            .values(used_at=sessions.now())
        )
        raw = secrets.token_urlsafe(40)
        db.add(
            EmailChallenge(
                user_id=user.user_id,
                digest=sessions.digest(raw),
                purpose=purpose,
                expires_at=sessions.now() + dt.timedelta(minutes=15),
                version=user.session_version,
            )
        )
        db.flush()
        gateway().send("email", email.lower(), purpose, raw)


def redeem(db: Session, raw: str, new: str | None, code: str | None) -> None:
    purpose = "RESET" if new else "VERIFY"
    invalid = DomainError("INVALID_TOKEN", "الرابط منتهي الصلاحية أو غير صالح")
    with unit_of_work(db):
        key = sessions.digest(raw)
        uid = db.scalar(select(EmailChallenge.user_id).where(EmailChallenge.digest == key))
        if not uid:
            raise invalid
        user = db.get(User, uid, with_for_update=True)
        item = db.get(EmailChallenge, key, with_for_update=True)
        if (
            not item
            or not user
            or user.status != "ACTIVE"
            or item.used_at
            or item.version != user.session_version
            or item.purpose != purpose
            or item.expires_at.replace(tzinfo=dt.UTC) <= sessions.now()
        ):
            raise invalid
        item.used_at = sessions.now()
        cred = db.get(Credentials, uid, with_for_update=True)
        if new:
            if cred and cred.enabled:
                throttle("reset-factor", str(uid), 6)
                factor(cred, code)
            inbox.notify(db, uid, "PASSWORD_RESET", uid, source=uuid4())
            user.password_hash = hash_password(new)
            sessions.revoke_all(db, user)
        else:
            if not cred:
                cred = Credentials(user_id=uid)
                db.add(cred)
            cred.verified = True
        db.add(SecurityEvent(user_id=uid, event=purpose + "_COMPLETED"))
