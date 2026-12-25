import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import UUID

import pytest
from sqlalchemy import event, select

from app.core.db import SessionLocal
from app.models import BankAccount, LedgerEntry, LedgerTransaction, OtpChallenge, ReviewCase, Transfer
from app.models.banking import PaymentRequest, ReconciliationRun
from app.modules.administration.application.queries import audit
from app.modules.ledger.application.reconcile import reconcile_if_due
from app.modules.reviews.application.queries import queue_page
from app.modules.support.application.queries import ticket_page
from tests.conftest import login, wav_bytes
from tests.integration.test_payments import API, challenge, send
from tests.test_uc02_uc04_cases import _submit


def test_queries_no_per_row_reads(test_db, client, customer, reviewer, admin, fake_ai):
    fake_ai(score=0.9)
    for _ in range(3):
        assert _submit(client, customer).status_code == 201
    uid = UUID(client.get(API + "/auth/me", headers=customer).json()["user_id"])
    calls = []

    def observe(conn, cursor, statement, *args):
        calls.append(statement)

    with SessionLocal() as db:
        event.listen(test_db, "before_cursor_execute", observe)
        try:
            cases = queue_page(db, None, 10, 0)
            tickets = ticket_page(db, uid, 10, 0)
            logs = audit(db, 10, 0)
            assert len(calls) == 3
            assert len(cases) == len(tickets) == 3 and len(logs) >= 3
            assert {c.spoof_score for c in cases} == {Decimal("0.9")}
            assert {c.reference for c in cases} == {t.case_reference for t in tickets}
        finally:
            event.remove(test_db, "before_cursor_execute", observe)
    for path, auth in [
        ("/tickets", customer),
        ("/cases", reviewer),
        ("/admin/users", admin),
        ("/admin/audit", admin),
    ]:
        first = client.get(API + path + "?limit=1", headers=auth).json()
        second = client.get(API + path + "?limit=1&offset=1", headers=auth).json()
        assert len(first) == len(second) == 1 and first != second
        assert client.get(API + path + "?limit=501", headers=auth).status_code == 422


def test_scheduled_once_per_interval(test_db):
    assert reconcile_if_due(0) is None
    if test_db.dialect.name == "postgresql":
        with ThreadPoolExecutor(max_workers=3) as pool:
            assert sum(run is not None for run in pool.map(reconcile_if_due, [24] * 3)) == 1
    else:
        assert reconcile_if_due(24).issue_count == 0
    assert reconcile_if_due(24) is None
    with SessionLocal.begin() as db:
        db.scalar(select(ReconciliationRun)).created_at = dt.datetime.now(dt.UTC) - dt.timedelta(hours=25)
    assert reconcile_if_due(24).accounts_checked == 2


def test_rollback_includes_idempotency_key(client, customer, monkeypatch):
    body = challenge(client, customer, "121.25")

    def unavailable(*args, **kwargs):
        raise RuntimeError("lost audit")

    with monkeypatch.context() as m:
        m.setattr("app.modules.transfers.application.settlement.append_audit", unavailable)
        with pytest.raises(RuntimeError, match="lost audit"):
            send(client, customer, body)
    with SessionLocal() as db:
        for model in (PaymentRequest, LedgerTransaction, LedgerEntry, Transfer):
            assert db.scalar(select(model)) is None
        assert db.scalar(select(OtpChallenge)).status == "PENDING"
        assert db.get(BankAccount, UUID(body["source_account_id"])).available_balance == 24850
    assert send(client, customer, body).status_code == 200


def test_party_cannot_claim_or_reverse(client, customer, admin, reviewer):
    transaction = send(client, customer, challenge(client, customer, "19.20")).json()
    assert send(client, customer, challenge(client, customer, "5050"), "held-1111").status_code == 202
    with SessionLocal() as db:
        owner = db.scalar(select(BankAccount.customer_id).where(BankAccount.account_number == "100058329017"))
        case = db.scalar(select(ReviewCase.case_id))
    url = f"{API}/admin/users/{owner}/roles"
    assert client.put(url, headers=admin, json=["CUSTOMER", "SYSTEM_ADMIN"]).status_code == 200
    recipient = login(client, "noura@example.com", "Customer#2026")
    assert client.post(f"{API}/cases/{case}/claim", headers=recipient).json()["code"] == "SELF_REVIEW"
    assert client.post(f"{API}/cases/{case}/claim", headers=reviewer).status_code == 200
    posting = client.get(API + "/transfers/" + transaction["transfer_id"], headers=recipient).json()[
        "posting"
    ]
    assert (
        client.post(f"{API}/admin/ledger/{posting}/reverse", headers=recipient).json()["code"]
        == "SELF_REVIEW"
    )
    assert client.get(API + "/admin/permissions", headers=reviewer).status_code == 403
    assert "cases.view" in client.get(API + "/admin/permissions", headers=admin).json()["REVIEW_EMPLOYEE"]
    assert client.get(API + "/admin/security-events", headers=reviewer).status_code == 403
    client.post(API + "/auth/logout", headers=recipient)
    assert client.get(API + "/admin/security-events", headers=admin).json()[0]["event"] == "LOGOUT"


def test_competing_payments_cannot_overdraw(test_db, client, customer):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires row locks")
    with SessionLocal.begin() as db:
        db.scalar(
            select(BankAccount).where(BankAccount.account_number == "100029485612")
        ).available_balance = 150
    requests = [challenge(client, customer, "100") for i in range(2)]
    gate = Barrier(2)

    def pay(i):
        gate.wait(10)
        return send(client, customer, requests[i], f"payment-{i}").status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(pay, range(2))) == [200, 422]
    with SessionLocal() as db:
        assert db.get(BankAccount, UUID(requests[0]["source_account_id"])).available_balance == 50
        assert len(db.scalars(select(PaymentRequest)).all()) == 1


def test_concurrent_review_single_settlement(test_db, client, customer, reviewer, admin):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires row locks")
    assert send(client, customer, challenge(client, customer, "5000")).status_code == 202
    case = client.get(API + "/cases", headers=reviewer).json()[0]["case_id"]
    base = f"{API}/cases/{case}"
    gate = Barrier(2)

    def claim(headers):
        gate.wait(10)
        return client.post(base + "/claim", headers=headers).status_code

    def decide(auth):
        gate.wait(10)
        return client.post(
            base + "/decision",
            headers=auth,
            json={"decision": "ACCEPTED", "rationale": "independent verification"},
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(claim, [reviewer, admin]))
        assert sorted(results) == [200, 409]
        auth = [reviewer, admin][results.index(200)]
        assert sorted(pool.map(decide, [auth, auth])) == [200, 409]
    with SessionLocal() as db:
        assert len(db.scalars(select(LedgerTransaction)).all()) == 1
    assert reconcile_if_due(24).issue_count == 0


def test_reject_malformed_recordings(client, customer):
    audio = wav_bytes()
    for corrupt in (
        audio[:-1],
        audio[:20] + b"\x03\x00" + audio[22:],
        audio[:16] + b"\x01\0\0\0" + audio[20:],
    ):
        assert _submit(client, customer, data=corrupt).json()["code"] == "INVALID_AUDIO"
    fake = b"fLaC\x80\x00\x00\x22" + bytes(10) + ((16000 << 44) + 80000).to_bytes(8, "big") + bytes(50)
    assert _submit(client, customer, filename="x.flac", data=fake).json()["code"] == "INVALID_AUDIO"


def test_both_directions_pagination_and_business_day(client, customer, monkeypatch):
    from app.core.config import get_settings
    from app.shared.domain.calendar import today
    from tests.test_uc01_transfer import _execute, _precheck

    monkeypatch.setattr(get_settings(), "business_timezone", "Asia/Riyadh")
    body = challenge(client, customer, "85.25")
    assert send(client, customer, body).status_code == 200
    other = login(client, "noura@example.com", "Customer#2026")
    c = _precheck(client, other, 25, "100029485612").json()
    assert _execute(client, other, 25, c["otp_id"], c["dev_otp_code"], "100029485612").status_code == 200
    url = API + "/accounts/" + body["source_account_id"]
    boundary = today("Asia/Riyadh")[0]
    with SessionLocal.begin() as db:
        for transfer in db.scalars(select(Transfer)):
            stamp = boundary if transfer.amount == 25 else boundary - dt.timedelta(seconds=1)
            transfer.created_at = stamp
            db.scalar(
                select(LedgerTransaction).where(LedgerTransaction.transfer_id == transfer.transfer_id)
            ).posted_at = stamp
    date = (boundary + dt.timedelta(hours=3)).date().isoformat()
    history = url + "/transfers"
    assert client.get(API + "/accounts", headers=customer).json()[0]["daily_used"] in ("0", "0.00")
    assert client.get(history + "?limit=1&offset=1", headers=customer).json()[0]["amount"] == "85.25"
    assert client.get(history + "?limit=1", headers=customer).json()[0]["amount"] == "25.00"
    assert len(client.get(history + "?start=" + date + "&direction=incoming", headers=customer).json()) == 1
    statement = client.get(url + "/statement?start=" + date + "&end=" + date, headers=customer).json()
    assert (statement["opening"], statement["closing"], statement["count"]) == ("24764.75", "24789.75", 1)
    assert client.get(url + "/statement?start=2026-01-02&end=2026-01-01", headers=customer).status_code == 422


def test_delivery_provider_contract_and_error_handling(monkeypatch):
    import httpx

    from app.core.config import get_settings
    from app.modules.identity.infrastructure import delivery
    from app.shared.domain.exceptions import DomainError

    settings = get_settings()
    monkeypatch.setattr(settings, "delivery_url", "https://gateway.invalid/send")
    monkeypatch.setattr(settings, "delivery_token", "fake")
    calls = []

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(202 if len(calls) == 1 else 503)

    monkeypatch.setattr(delivery.httpx, "post", post)
    delivery.gateway().send("email", "a@example.com", "VERIFY", "token")
    assert calls[0][0] == settings.delivery_url
    assert calls[0][1]["headers"]["Authorization"] == "Bearer fake"
    assert calls[0][1]["json"] == dict(
        channel="email", recipient="a@example.com", template="VERIFY", code="token"
    )
    with pytest.raises(DomainError) as failure:
        delivery.gateway().send("sms", "+966512345678", "TRANSFER", "123456")
    assert failure.value.code == "DELIVERY_UNAVAILABLE"


def test_disabled_and_expired_sessions(client, customer):
    from app.models.identity import Device

    with SessionLocal.begin() as db:
        db.scalar(select(Device)).expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1)
    assert client.get(API + "/auth/me", headers=customer).status_code == 401
    fresh = login(client, "ahmad@example.com", "Customer#2026")
    with SessionLocal.begin() as db:
        from app.models import User

        db.scalar(select(User).where(User.email == "ahmad@example.com")).status = "SUSPENDED"
    assert client.get(API + "/auth/me", headers=fresh).status_code == 401
