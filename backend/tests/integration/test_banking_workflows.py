import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AudioFile, BankAccount
from tests.conftest import wav_bytes
from tests.test_uc01_transfer import _accounts, _execute, _precheck

API = "/api/v1"


def transfer(client, customer, amount):
    pre = _precheck(client, customer, amount).json()
    return _execute(client, customer, amount, pre["otp_id"], pre["dev_otp_code"]).json()


def test_bound_otp_and_reversal(client, customer, admin, reviewer):
    pre = _precheck(client, customer, 100).json()

    def send(amount):
        return _execute(client, customer, amount, pre["otp_id"], pre["dev_otp_code"])

    assert send(110).json()["code"] == "INVALID_OTP"
    assert send("100.00").status_code == 200
    ledger = API + "/admin/ledger"
    tx = client.get(ledger, headers=admin).json()[0]
    url = ledger + "/" + tx["ledger_tx_id"] + "/reverse"
    assert client.post(url, headers=reviewer).status_code == 403
    result = client.post(url, headers=admin)
    assert result.status_code == 200
    assert client.post(url, headers=admin).status_code == 409
    assert (
        client.post(ledger + "/" + result.json()["ledger_tx_id"] + "/reverse", headers=admin).status_code
        == 409
    )
    acc = _accounts(client, customer)[0]
    assert Decimal(acc["available_balance"]) == 24850
    assert (
        client.get(API + "/accounts/" + acc["account_id"] + "/transfers", headers=customer).json()[0][
            "status"
        ]
        == "REVERSED"
    )


def test_settings_roles_and_reports(client, admin, reviewer, customer, tmp_path, monkeypatch):
    url = API + "/admin"
    for key, value in [
        ("risk.audio_threshold", "0.90"),
        ("risk.audio_alert_threshold", "NaN"),
        ("account.default_daily_limit", "0"),
        ("audio.retention_days", "1.5"),
    ]:
        assert (
            client.put(url + "/settings", headers=admin, json={"key": key, "value": value}).status_code == 422
        )
    target = client.get(API + "/auth/me", headers=customer).json()["user_id"]
    roles = url + "/users/" + target + "/roles"
    for names in [[], ["CUSTOMER", "CUSTOMER"], ["INVALID"]]:
        assert client.put(roles, headers=admin, json=names).status_code == 422
    assert client.put(roles, headers=admin, json=["REVIEW_EMPLOYEE", "CUSTOMER"]).status_code == 200
    assert client.get(API + "/auth/me", headers=customer).status_code == 401
    monkeypatch.setattr(get_settings(), "model_reports_dir", tmp_path)
    reports = url + "/model-reports"
    assert client.get(reports, headers=reviewer).status_code == 403
    report = {
        "model_version": "test",
        "conditions": [{"condition": "clean", "eer": 0.1, "auc": 0.9, "confusion_matrix": [[1, 2], [3, 4]]}],
    }
    (tmp_path / "ok.json").write_text(json.dumps(report))
    (tmp_path / "bad.json").write_text("not valid")
    (tmp_path / "invalid.json").write_text(json.dumps(report).replace("0.9", "1.25"))
    assert client.get(reports, headers=admin).json() == [report]


def test_password_rotation(client, customer):
    url = API + "/auth"
    data = {"current_password": "incorrect", "new_password": "Customer#2027"}
    assert client.put(url + "/password", headers=customer, json=data).status_code == 422
    data["current_password"] = "Customer#2026"
    assert client.put(url + "/password", headers=customer, json=data).status_code == 204
    assert client.get(url + "/me", headers=customer).status_code == 401
    assert (
        client.post(
            url + "/login", json={"email": "ahmad@example.com", "password": data["new_password"]}
        ).status_code
        == 200
    )


def submit(client, customer, kind, **fields):
    return client.post(
        API + "/tickets",
        headers=customer,
        data={
            "request_type": kind,
            "account_id": _accounts(client, customer)[0]["account_id"],
            "description": "Requested change",
            "consent": "true",
            **fields,
        },
        files={"file": ("voice.wav", wav_bytes())},
    )


def decide(client, reviewer, case):
    return client.post(
        API + "/cases/" + case + "/decision",
        headers=reviewer,
        json={"decision": "ACCEPTED", "rationale": "Identity verified"},
    )


def test_ordinary_ticket_approval_and_consent(client, customer, reviewer, fake_ai):
    fake_ai()
    assert submit(client, customer, "RAISE_LIMIT", requested_limit="1").status_code == 422
    assert (
        submit(client, customer, "RAISE_LIMIT", requested_limit="22000", consent="false").status_code == 422
    )
    assert submit(client, customer, "RAISE_LIMIT", requested_limit="22000").status_code == 201
    url = API + "/cases/submitted"
    assert client.get(url, headers=customer).status_code == 403
    ticket = client.get(url, headers=reviewer).json()[0]
    url += "/" + ticket["ticket_id"] + "/claim"
    case = client.post(url, headers=reviewer).json()["case_id"]
    assert client.post(url, headers=reviewer).status_code == 409
    assert decide(client, reviewer, case).status_code == 200
    assert Decimal(_accounts(client, customer)[0]["daily_limit"]) == 22000
    assert decide(client, reviewer, case).status_code == 409


def test_contact_case(client, customer, reviewer, fake_ai):
    fake_ai(score=0.95)
    assert submit(client, customer, "UPDATE_CONTACT", requested_phone="abc").status_code == 422
    assert submit(client, customer, "UPDATE_CONTACT", requested_phone="+966512345678").status_code == 201
    case = client.get(API + "/cases", headers=reviewer).json()[0]["case_id"]
    client.post(API + "/cases/" + case + "/claim", headers=reviewer)
    assert decide(client, reviewer, case).status_code == 200
    assert client.get(API + "/auth/me", headers=customer).json()["contact_phone"] == "+966512345678"


def test_release_respects_other_claim_and_rolls_back(client, customer, reviewer, admin, fake_ai):
    fake_ai(score=0.95)
    held = transfer(client, customer, 5000)
    original = client.get(API + "/cases", headers=reviewer).json()[0]["case_id"]
    client.post(API + "/cases/" + original + "/claim", headers=reviewer)
    assert (
        submit(client, customer, "RELEASE_HELD", related_transfer_id=held["transfer_id"]).status_code == 201
    )
    case = client.get(API + "/cases?status=OPEN", headers=admin).json()[0]["case_id"]
    client.post(API + "/cases/" + case + "/claim", headers=admin)
    assert decide(client, admin, case).status_code == 409
    assert client.get(API + "/cases/" + case + "/audio", headers=admin).status_code == 200
    assert Decimal(_accounts(client, customer)[0]["frozen_balance"]) == 5000
    with SessionLocal() as db:
        assert db.scalar(select(AudioFile)).review_copy_status == "RETAINED"


def test_release_settles_once(client, customer, reviewer, fake_ai):
    fake_ai(score=0.95)
    held = transfer(client, customer, 5000)
    assert (
        submit(client, customer, "RELEASE_HELD", related_transfer_id=held["transfer_id"]).status_code == 201
    )
    cases = client.get(API + "/cases", headers=reviewer).json()
    case = next(c["case_id"] for c in cases if c["subject_type"] == "TICKET")
    client.post(API + "/cases/" + case + "/claim", headers=reviewer)
    assert decide(client, reviewer, case).status_code == 200
    assert len(client.get(API + "/cases?status=ACCEPTED", headers=reviewer).json()) == 2
    assert len(client.get(API + "/admin/ledger", headers=reviewer).json()) == 1
    assert Decimal(_accounts(client, customer)[0]["frozen_balance"]) == 0


@pytest.mark.parametrize("replay", [True, False])
def test_concurrent_transfer_guards(test_db, client, customer, replay):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL row locks")
    with SessionLocal.begin() as db:
        db.scalar(select(BankAccount).where(BankAccount.account_number == "100029485612")).daily_limit = 150
    pre = _precheck(client, customer, 100).json()
    second = pre if replay else _precheck(client, customer, 100).json()
    gate = Barrier(2)

    def send(challenge):
        gate.wait(timeout=10)
        return _execute(client, customer, 100, challenge["otp_id"], challenge["dev_otp_code"]).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(send, [pre, second])) == [200, 401 if replay else 422]
    assert Decimal(_accounts(client, customer)[0]["available_balance"]) == 24750
