from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import current_user
from app.core.config import get_settings
from app.core.db import get_db
from app.models import User
from app.modules.identity.application import commands, queries, sessions
from app.modules.identity.infrastructure.limits import throttle
from app.schemas import ChangePasswordIn, LoginIn, RegisterIn, TokenOut, UserOut
from app.shared.domain.exceptions import DomainError

router = APIRouter(prefix="/auth", tags=["auth"])


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=128)


class Password(BaseModel):
    password: str = Field(max_length=128)
    totp: str | None = Field(None, pattern="^[0-9]{6}$")


class Factor(Password):
    totp: str = Field(pattern="^[0-9]{6}$")


class Email(BaseModel):
    email: EmailStr


class EmailProof(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class Reset(EmailProof):
    new_password: str = Field(min_length=8, max_length=128)
    totp: str | None = Field(None, pattern="^[0-9]{6}$")

    @field_validator("new_password")
    @classmethod
    def strong(cls, value: str) -> str:
        return RegisterIn.password_strength(value)


def ip(request: Request) -> str:
    return request.client.host if request.client else "local"


def browser(request: Request) -> bool:
    return request.headers.get("X-Sada-Client") == "web"


def result(response: Response, pair: sessions.Tokens) -> TokenOut:
    settings = get_settings()
    if not pair.csrf:
        return TokenOut(access_token=pair.access, refresh_token=pair.refresh, roles=pair.roles)
    for name, token in (("access", pair.access), ("refresh", pair.refresh), ("csrf", pair.csrf)):
        response.set_cookie(
            "sada_" + name,
            token,
            httponly=name != "csrf",
            secure=settings.environment == "production",
            samesite="strict",
            path="/api/v1/auth" if name == "refresh" else "/",
            max_age=settings.access_token_minutes * 60 if name == "access" else settings.session_days * 86400,
        )
    return TokenOut(access_token="", token_type="cookie", roles=pair.roles)


def clear(response: Response) -> None:
    for name in ("access", "csrf", "refresh"):
        response.delete_cookie("sada_" + name, path="/api/v1/auth" if name == "refresh" else "/")


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    throttle("register", ip(request), 10)
    return result(
        response, commands.register(db, body, request.headers.get("user-agent", ""), browser(request))
    )


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    return result(
        response,
        commands.login(db, body, request.headers.get("user-agent", ""), browser(request), ip(request)),
    )


@router.post("/refresh", response_model=TokenOut)
def refresh(
    request: Request, response: Response, body: RefreshIn | None = None, db: Session = Depends(get_db)
):
    throttle("refresh", ip(request), 100)
    secret = request.cookies.get("sada_refresh") if browser(request) else body.refresh_token if body else None
    if not secret:
        raise sessions.unauthorized()
    return result(
        response, sessions.rotate(db, secret, browser(request), request.headers.get("X-CSRF-Token"))
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return queries.profile(db, user)


@router.get("/sessions", response_model=list[out.DeviceOut])
def devices(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return queries.devices(db, user, request.state.device.session_id)


@router.delete("/sessions/{key}", status_code=204)
def revoke_device(
    key: UUID,
    request: Request,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    sessions.revoke(db, user, key)
    if request.state.device.session_id == key:
        clear(response)


@router.post("/logout", status_code=204)
def logout(
    request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    sessions.revoke(db, user, request.state.device.session_id)
    clear(response)


@router.post("/logout-all", status_code=204)
def logout_all(response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    sessions.revoke(db, user, None)
    clear(response)


@router.put("/password", status_code=204)
def change_password(
    body: ChangePasswordIn,
    response: Response,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    commands.change_password(db, user, body.current_password, body.new_password)
    clear(response)


@router.post("/reauth", status_code=204)
def reauth(
    body: Password, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    commands.reauthenticate(db, user, request.state.device, body.password, body.totp)


@router.post("/totp/enroll", response_model=out.EnrollmentOut)
def enroll(body: Password, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return commands.enroll(db, user, body.password)


@router.post("/totp/enable", status_code=204)
def enable(
    body: Factor, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    commands.toggle(db, user, body.password, body.totp, True)
    clear(response)


@router.post("/totp/disable", status_code=204)
def disable(
    body: Factor, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    commands.toggle(db, user, body.password, body.totp, False)
    clear(response)


@router.post("/email/request", response_model=out.AcceptedOut, status_code=202)
def request_verification(user: User = Depends(current_user), db: Session = Depends(get_db)):
    commands.request_email(db, user.email, "VERIFY")
    return {"accepted": True}


@router.post("/email/verify", status_code=204)
def verify(body: EmailProof, request: Request, db: Session = Depends(get_db)):
    throttle("proof", ip(request), 20)
    commands.redeem(db, body.token, None, None)


@router.post("/password/forgot", response_model=out.AcceptedOut, status_code=202)
def forgot(body: Email, request: Request, db: Session = Depends(get_db)):
    throttle("forgot", ip(request), 10, 900)
    try:
        commands.request_email(db, body.email, "RESET")
    except DomainError as exc:
        if exc.code != "DELIVERY_UNAVAILABLE":
            raise
    return {"accepted": True}


@router.post("/password/reset", status_code=204)
def reset(body: Reset, request: Request, db: Session = Depends(get_db)):
    throttle("proof", ip(request), 20)
    commands.redeem(db, body.token, body.new_password, body.totp)
