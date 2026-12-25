import datetime as dt
import os
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pyotp
import pytest
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import User
from app.models.identity import Credentials, Device, Grant, Refresh, SecurityEvent
from app.modules.identity.application.sessions import digest
from app.modules.identity.infrastructure import delivery, limits
from app.shared.domain.exceptions import DomainError
from tests.test_uc01_transfer import _precheck

AUTH = "/api/v1/auth"
LOGIN = {"email": "ahmad@example.com", "password": "Customer#2026"}
WEB = {"X-Sada-Client": "web"}


def test_cookie_rotation_csrf_and_logout(client):
    r = client.post(AUTH + "/login", headers=WEB, json=LOGIN)
    assert r.status_code == 200 and not r.json()["access_token"] and not r.json()["refresh_token"]
    assert r.headers["cache-control"] == "no-store"
    cookies = r.headers.get_list("set-cookie")
    assert sum("HttpOnly" in cookie for cookie in cookies) == 2
    assert all("samesite=strict" in c.lower() for c in cookies)
    before = client.cookies["sada_refresh"]
    headers = {**WEB, "X-CSRF-Token": client.cookies["sada_csrf"]}
    assert client.post(AUTH + "/refresh", headers=WEB).status_code == 403
    assert client.post(AUTH + "/logout").status_code == 403
    assert client.post(AUTH + "/refresh", headers=headers).status_code == 200
    assert client.cookies["sada_refresh"] != before
    assert client.get(AUTH + "/me").status_code == 200
    assert client.post(AUTH + "/logout", headers=headers).status_code == 204
    assert client.get(AUTH + "/me").status_code == 401


def test_refresh_reuse_revokes_only_affected_session(client, customer):
    tokens = client.post(AUTH + "/login", json=LOGIN).json()
    refresh = {"refresh_token": tokens["refresh_token"]}
    result = client.post(AUTH + "/refresh", json=refresh)
    assert result.status_code == 200
    with SessionLocal() as db:
        assert db.get(Refresh, digest(tokens["refresh_token"])).used_at
    assert client.post(AUTH + "/refresh", json=refresh).status_code == 401
    assert (
        client.get(
            AUTH + "/me", headers={"Authorization": "Bearer " + result.json()["access_token"]}
        ).status_code
        == 401
    )
    assert client.get(AUTH + "/me", headers=customer).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(SecurityEvent).where(SecurityEvent.event == "REFRESH_REUSE"))


def test_devices_logout_and_permissions(client, customer):
    second = client.post(AUTH + "/login", json=LOGIN).json()
    devices = client.get(AUTH + "/sessions", headers=customer).json()
    assert len(devices) == 2
    other = next(d["session_id"] for d in devices if not d["current"])
    assert client.delete(AUTH + "/sessions/" + other, headers=customer).status_code == 204
    assert (
        client.get(AUTH + "/me", headers={"Authorization": "Bearer " + second["access_token"]}).status_code
        == 401
    )
    with SessionLocal.begin() as db:
        db.execute(delete(Grant).where(Grant.permission == "accounts.view"))
    assert client.get("/api/v1/accounts", headers=customer).status_code == 403
    assert client.post(AUTH + "/logout-all", headers=customer).status_code == 204
    assert client.get(AUTH + "/me", headers=customer).status_code == 401


def test_reauthentication_window(client, admin):
    with SessionLocal.begin() as db:
        db.scalar(select(Device)).authenticated_at = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=10)
    url = "/api/v1/admin/settings"
    body = {"key": "audio.retention_days", "value": "21"}
    assert client.put(url, headers=admin, json=body).json()["code"] == "REAUTH_REQUIRED"
    assert client.post(AUTH + "/reauth", headers=admin, json={"password": "Admin#2026"}).status_code == 204
    assert client.put(url, headers=admin, json=body).status_code == 200


def test_single_use_recovery_and_verification(client, customer):
    assert client.post(AUTH + "/email/request", headers=customer).status_code == 202
    token = delivery.local.messages[-1]["code"]
    assert client.post(AUTH + "/email/verify", json={"token": token}).status_code == 204
    assert client.post(AUTH + "/email/verify", json={"token": token}).status_code == 422
    assert client.get(AUTH + "/me", headers=customer).json()["email_verified"]
    wrong = client.post(AUTH + "/password/forgot", json={"email": "missing@example.com"})
    right = client.post(AUTH + "/password/forgot", json={"email": LOGIN["email"]})
    assert right.status_code == wrong.status_code == 202 and right.json() == wrong.json()
    reset = {"token": delivery.local.messages[-1]["code"], "new_password": "NewSecure#2030"}
    assert client.post(AUTH + "/password/reset", json=reset).status_code == 204
    assert client.post(AUTH + "/password/reset", json=reset).status_code == 422
    assert client.get(AUTH + "/me", headers=customer).status_code == 401
    assert client.post(AUTH + "/login", json=LOGIN).status_code == 401
    assert client.post(AUTH + "/login", json={**LOGIN, "password": reset["new_password"]}).status_code == 200


def test_totp_enrollment_and_replay(client, customer, monkeypatch):
    import time

    password = {"password": LOGIN["password"]}
    uri = client.post(AUTH + "/totp/enroll", headers=customer, json=password).json()["uri"]
    secret = parse_qs(urlparse(uri).query)["secret"][0]
    otp = pyotp.TOTP(secret)
    t = int(time.time())
    monkeypatch.setattr(time, "time", lambda: t)
    assert (
        client.post(AUTH + "/totp/enable", headers=customer, json={**password, "totp": otp.at(t)}).status_code
        == 204
    )
    with SessionLocal() as db:
        assert secret not in db.scalar(select(Credentials)).totp_secret
    assert client.post(AUTH + "/login", json=LOGIN).json()["code"] == "MFA_REQUIRED"
    assert client.post(AUTH + "/login", json={**LOGIN, "totp": otp.at(t)}).status_code == 401
    assert client.post(AUTH + "/login", json={**LOGIN, "totp": otp.at(t + 30)}).status_code == 200


def test_sms_adapter_and_login_limits(client, customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "otp_dev_echo", False)
    assert _precheck(client, customer, 100).json()["code"] == "PHONE_REQUIRED"
    with SessionLocal.begin() as db:
        db.scalar(select(User).where(User.email == LOGIN["email"])).contact_phone = "+966512345678"
    assert _precheck(client, customer, 100).json()["dev_otp_code"] is None
    assert delivery.local.messages[-1]["channel"] == "sms"
    for i in range(11):
        limits.throttle("login", LOGIN["email"], 12)
    assert client.post(AUTH + "/login", json=LOGIN).status_code == 429


def test_redis_limits(monkeypatch):
    url = os.getenv("SADA_TEST_REDIS_URL")
    if not url:
        pytest.skip("requires isolated Redis")
    monkeypatch.setattr(get_settings(), "redis_url", url)
    monkeypatch.setattr(get_settings(), "redis_limits", True)
    key = str(uuid4())
    assert limits.throttle("test", key, 1) == 1
    with pytest.raises(DomainError, match="تجاوزت"):
        limits.throttle("test", key, 1)
