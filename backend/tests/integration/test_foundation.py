import logging
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.api.v1.accounts import transfer_out
from app.bootstrap import create_app
from app.core.db import SessionLocal, get_db
from app.models import AuditLog, BankAccount, OtpChallenge, SystemSetting, Transfer
from app.services import settings_store
from app.shared.infrastructure.unit_of_work import unit_of_work
from tests.test_uc01_transfer import _accounts, _execute, _precheck
from tests.test_uc02_uc04_cases import _submit


def test_factory_and_log_safety(caplog):
    app = create_app()
    client = TestClient(app)
    with caplog.at_level(logging.INFO, logger="uvicorn.error.sada"):
        assert client.get("/health").json()["env"] == "test"
        response = client.get("/ready")
        assert response.status_code == 200
        request_id = response.headers["x-request-id"]
        client.get(
            "/api/v1/accounts/lookup/secret123?key=sensitive456",
            headers={"Authorization": "Bearer private789"},
        )
    assert request_id in caplog.text
    assert all(x not in caplog.text for x in ["secret123", "sensitive456", "private789"])

    class Offline:
        def execute(self, query):
            raise OperationalError("hidden", {}, Exception("offline"))

    app.dependency_overrides[get_db] = Offline
    assert client.get("/ready").status_code == 503


def test_read_defaults_never_write(client, reviewer):
    assert (
        client.get("/api/v1/admin/settings", headers=reviewer).json()["settings"] == settings_store.DEFAULTS
    )
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(SystemSetting)) == 0
        with unit_of_work(db):
            settings_store.initialize_settings(db)
            settings_store.initialize_settings(db)
        assert db.scalar(select(func.count()).select_from(SystemSetting)) == len(settings_store.DEFAULTS)


def test_commit_failure_rolls_back_all_changes():
    with SessionLocal() as db:
        account = db.scalars(select(BankAccount)).first()
        amount = account.available_balance
        with pytest.raises(IntegrityError), unit_of_work(db):
            account.available_balance = Decimal("123")
            db.flush()
            db.add_all([SystemSetting(setting_key="duplicate", setting_value="1") for _ in range(2)])
        assert account.available_balance == amount
        assert db.scalar(select(SystemSetting)) is None


def test_command_rollback_restores_otp_and_posting(client, customer, monkeypatch):
    pre = _precheck(client, customer, 100).json()

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    with monkeypatch.context() as patch:
        patch.setattr("app.modules.transfers.application.settlement.append_audit", fail)
        with pytest.raises(RuntimeError, match="audit failure"):
            _execute(client, customer, 100, pre["otp_id"], pre["dev_otp_code"])
    with SessionLocal() as db:
        assert db.scalar(select(Transfer)) is None
        assert db.get(OtpChallenge, uuid.UUID(pre["otp_id"])).status == "PENDING"
    assert _accounts(client, customer)[0]["available_balance"] == "24850.00"
    assert _execute(client, customer, 100, pre["otp_id"], pre["dev_otp_code"]).status_code == 200


def test_history_projection_and_access(client, customer, reviewer):
    account = _accounts(client, customer)[0]
    history = f"/api/v1/accounts/{account['account_id']}/transfers"
    assert client.get(history, headers=reviewer).status_code == 404
    for amount in (1250, 5000):
        pre = _precheck(client, customer, amount).json()
        result = _execute(client, customer, amount, pre["otp_id"], pre["dev_otp_code"]).json()
        # Compare with the previous history serializer after database scale/timezone conversion.
        with SessionLocal() as db:
            transfer = db.get(Transfer, uuid.UUID(result["transfer_id"]))
            expected = transfer_out(db, transfer).model_dump(mode="json")
        assert client.get(history, headers=customer).json()[0] == expected
    assert result["triggered_rules"] == ["LARGE_AMOUNT"]
    with SessionLocal() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.event_type == "CREATE_HOLD"))


def test_settings_and_open_case_facts(client, customer, admin, fake_ai):
    changed = client.put(
        "/api/v1/admin/settings", headers=admin, json={"key": "risk.audio_threshold", "value": "0.55"}
    )
    assert changed.status_code == 200
    fake_ai(score=0.6)
    assert _submit(client, customer).json()["status"] == "PENDING_REVIEW"
    fake_ai(status="UNAVAILABLE")
    assert _submit(client, customer).json()["status"] == "PENDING_REVIEW"


def test_nested_transaction_ownership_is_rejected():
    with SessionLocal() as db:
        with pytest.raises(RuntimeError, match="Nested"), unit_of_work(db):
            settings_store.initialize_settings(db)
            with unit_of_work(db):
                pytest.fail("inner transaction must not run")
        assert db.scalar(select(SystemSetting)) is None


def test_registration_and_admin_commands(client, admin):
    details = {"full_name": "Demo Customer", "email": "new@example.com", "password": "DemoUser#123"}
    signup = client.post("/api/v1/auth/register", json=details)
    assert signup.status_code == 201
    assert client.post("/api/v1/auth/register", json=details).status_code == 409
    auth = {"Authorization": "Bearer " + signup.json()["access_token"]}
    assert _accounts(client, auth)[0]["available_balance"] == "10000.00"
    user = client.get("/api/v1/auth/me", headers=auth).json()
    path = "/api/v1/admin/users/" + user["user_id"] + "/roles"
    assert client.put(path, headers=admin, json=["UNKNOWN"]).status_code == 422
    assert client.get("/api/v1/auth/me", headers=auth).json()["roles"] == ["CUSTOMER"]
    assert client.put(path, headers=admin, json=["REVIEW_EMPLOYEE"]).json()["roles"] == ["REVIEW_EMPLOYEE"]


def test_reversal_command_commits_once(client, customer, admin):
    pre = _precheck(client, customer, 100).json()
    assert _execute(client, customer, 100, pre["otp_id"], pre["dev_otp_code"]).status_code == 200
    original = client.get("/api/v1/admin/ledger", headers=admin).json()[0]
    path = "/api/v1/admin/ledger/" + original["ledger_tx_id"] + "/reverse"
    assert client.post(path, headers=admin).json()["reversal_of_id"] == original["ledger_tx_id"]
    assert client.post(path, headers=admin).status_code == 409
    assert _accounts(client, customer)[0]["available_balance"] == "24850.00"
