import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models import AuditLog, BankAccount, User, UserRole
from app.modules.accounts.domain.beneficiary import normalized
from app.modules.accounts.infrastructure.export import export, safe
from app.modules.notifications.application import dispatch, queries
from app.modules.notifications.infrastructure import stream
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work
from tests.conftest import login
from tests.integration.test_payments import API, challenge, send

IN = API + "/notifications"
BEN = API + "/beneficiaries"
target = "100058329017"
data = {"account_number": "١٠٠٠٥٨٣٢٩٠١٧", "nickname": "  نور%  "}


def rows(client, headers, query=""):
    return client.get(IN + query, headers=headers).json()["items"]


def other(client):
    return login(client, "noura@example.com", "Customer#2026")


def test_recipient_access_and_search(client, customer, admin):
    assert normalized("۰۰۰۱۲۳") == "000123"
    url = API + "/accounts/lookup/"
    assert client.get(url + data["account_number"], headers=customer).json()["account_number"] == target
    for value in ["100029485612", "999999", "a12345"]:
        assert client.get(url + value, headers=customer).status_code in (404, 422)
        assert client.post(BEN, headers=customer, json={**data, "account_number": value}).status_code in (
            404,
            422,
        )
    for name in (" ", "a" * 81):
        assert client.post(BEN, headers=customer, json={**data, "nickname": name}).status_code == 422
    b = client.post(BEN, headers=customer, json=data).json()
    link = BEN + "/" + b["beneficiary_id"]
    assert b["nickname"] == "نور%"
    assert client.get(link, headers=customer).json()["account_number"] == target
    for q in ("١٧", "نورة", "%", "نور"):
        assert len(client.get(BEN, headers=customer, params={"q": q}).json()) == 1
    assert client.get(BEN + "?q=_", headers=customer).json() == []
    foreign = other(client)
    for method in ("GET", "PATCH", "DELETE"):
        assert (
            client.request(method, link, json={"nickname": "unrelated"}, headers=foreign).status_code == 404
        )
    assert client.get(BEN, headers=admin).status_code == 403
    assert client.patch(link, headers=customer, json={"nickname": " "}).status_code == 422
    assert client.patch(link, headers=customer, json={"nickname": "New"}).status_code == 204
    assert client.delete(link, headers=customer).status_code == 204
    with SessionLocal() as db:
        assert set(
            db.scalars(select(AuditLog.event_type).where(AuditLog.entity_id == UUID(b["beneficiary_id"])))
        ) == {"SAVE_BENEFICIARY", "RENAME_BENEFICIARY", "REMOVE_BENEFICIARY"}
        acc = db.scalar(select(BankAccount).where(BankAccount.account_number == target))
        for state in ("FROZEN", "CLOSED"):
            acc.status = state
            db.commit()
            assert client.get(url + target, headers=customer).status_code == 404
            assert client.post(BEN, headers=customer, json=data).status_code == 404


def test_postings_and_exports(client, customer, admin, monkeypatch):
    body = challenge(client, customer, "70.45")
    res = send(client, customer, body).json()
    send(client, customer, body)
    foreign = other(client)
    assert [r["event_type"] for r in rows(client, foreign, "?category=financial")] == ["RECEIVED"]
    assert len(rows(client, customer, "?category=financial")) == 1
    url = API + "/accounts/" + body["source_account_id"] + "/statement"
    for preset in ["today", "week", "thirty", "month", "previous"]:
        doc = client.get(url + "?preset=" + preset, headers=customer).json()
        assert doc["debits"] == ("0.00" if preset == "previous" else "70.45")
        assert doc["credits"] == "0.00" and doc["start"] <= doc["end"]
    assert client.get(url + "?preset=today&end=2020-01-01", headers=customer).status_code == 422
    tx = client.get(url, headers=customer).json()["rows"][0]["ledger_tx_id"]
    assert client.post(API + "/admin/ledger/" + tx + "/reverse", headers=admin).status_code == 200
    for direction, balance in [("incoming", "24850.00"), ("outgoing", "24779.55")]:
        doc = client.get(url + "?direction=" + direction, headers=customer).json()
        assert doc["opening"] == doc["closing"] == "24850.00"
        assert doc["credits"] == doc["debits"] == "70.45"
        assert doc["count"] == 1 and doc["period_count"] == 2
        assert doc["rows"][0]["transfer_id"] == res["transfer_id"]
        assert doc["rows"][0]["balance"] == balance
    for h in (customer, foreign):
        assert rows(client, h, "?category=financial")[0]["event_type"] == "REVERSED"
    for fmt in ["csv", "pdf"]:
        link = url + "?format=" + fmt + "&locale=ar&limit=1"
        assert client.get(link, headers=foreign).status_code == 404
        result = client.get(link, headers=customer)
        assert "no-store" in result.headers["cache-control"]
        assert "attachment" in result.headers["content-disposition"]
        if fmt == "pdf":
            assert result.content.startswith(b"%PDF") and b"Amiri" in result.content
        else:
            assert (
                "المدين" in result.text
                and "-70.45" in result.text
                and result.text.count(res["reference"]) == 2
            )
    doc["rows"] *= 41
    assert b"/Count 3" in export(doc, "pdf", "ar", "أحمد", "ref")
    for formula in (" =SUM()", "@X", "+X", "-50", "\tLink"):
        assert safe(formula).startswith("'")
    from app.modules.accounts.application import statements

    monkeypatch.setattr(statements, "statement", lambda *args: {"count": 10001})
    assert client.get(url + "?format=pdf", headers=customer).json()["code"] == "NARROW_PERIOD"
    with SessionLocal() as db:
        assert len(db.scalars(select(AuditLog).where(AuditLog.event_type == "EXPORT_STATEMENT")).all()) == 2


def test_isolation_read_state_and_page_boundary(client, customer):
    foreign = other(client)
    assert client.get(IN + "/stream").status_code == 401
    first = rows(client, customer)[0]
    assert first["event_type"] == "SIGNED_IN" and first["payload"] == {}
    key = first["notification_id"]
    assert client.get(IN + "/" + key, headers=customer).json() == first
    for suffix in ("", "/read", "/unread"):
        assert (
            client.request("PATCH" if suffix else "GET", IN + "/" + key + suffix, headers=foreign).status_code
            == 404
        )
    for verb, n in (("read", 0), ("read", 0), ("unread", 1), ("unread", 1)):
        assert client.patch(IN + "/" + key + "/" + verb, headers=customer).status_code == 204
        assert client.get(IN + "/unread-count", headers=customer).json()["count"] == n
    send(client, customer, challenge(client, customer, "20"))
    page = client.get(IN + "?limit=1", headers=customer).json()
    assert page["next_cursor"] == page["items"][0]["notification_id"]
    assert rows(client, customer, "?cursor=" + page["next_cursor"]) == [first]
    assert client.post(IN + "/read-all?through=" + key, headers=customer).status_code == 204
    assert rows(client, customer, "?unread=true") == page["items"]
    assert client.post(IN + "/read-all", headers=customer).status_code == 204
    assert not rows(client, customer, "?unread=true")


def test_held_visibility_and_staff_revocation(client, customer, reviewer):
    body = challenge(client, customer, "5000")
    send(client, customer, body)
    held = rows(client, customer)[0]
    assert held["event_type"] == "HELD" and set(held["payload"]) == {"reference", "amount", "currency"}
    assert not rows(client, other(client), "?category=financial")
    url = API + "/accounts/" + body["source_account_id"] + "/statement"
    assert client.get(url, headers=customer).json()["period_count"] == 0
    note = rows(client, reviewer, "?category=system")[0]
    assert note["event_type"] == "TRANSFER_REVIEW"
    with SessionLocal() as db, unit_of_work(db):
        uid = db.scalar(select(User.user_id).where(User.email == "maryam@sada.example"))
        db.execute(delete(UserRole).where(UserRole.user_id == uid))
    assert client.get(IN + "/" + note["notification_id"], headers=reviewer).status_code == 404
    assert not rows(client, reviewer, "?category=system")


def test_rollback_and_unavailable_broker(client, customer, monkeypatch):
    with SessionLocal() as db:
        uid = db.scalar(select(User.user_id).where(User.email == "ahmad@example.com"))
        version = queries.version(db, uid)
        with pytest.raises(RuntimeError), unit_of_work(db):
            dispatch.notify(db, uid, "SENT", uuid4())
            raise RuntimeError()
        assert queries.version(db, uid) == version
        with pytest.raises(ValueError):
            dispatch.notify(db, uid, "CALL_WAITING", uuid4())
        with pytest.raises(ValueError):
            dispatch.broadcast(db, "SIGNED_IN", uuid4())
        monkeypatch.setattr(get_settings(), "redis_inbox", True)
        monkeypatch.setattr(get_settings(), "redis_url", "redis://127.0.0.1:1/0")
        with unit_of_work(db):
            for _ in range(2):
                dispatch.notify(db, uid, "PASSWORD_CHANGED", uid)
        assert queries.version(db, uid) != version
    assert len(rows(client, customer)) == 2

    async def signals():
        async def pause(seconds):
            pass

        monkeypatch.setattr(asyncio, "sleep", pause)

        def check():
            raise DomainError("UNAUTHORIZED", "expired")

        for fn, expected in [(lambda: "new", "data: {}"), (check, "expired")]:
            event = stream.events(uid, fn, "old")
            assert "connected" in await anext(event)
            assert expected in await anext(event)
            await event.aclose()

    asyncio.run(signals())


def test_redis_after_commit(client, customer, monkeypatch):
    url = os.getenv("SADA_TEST_REDIS_URL")
    if not url:
        pytest.skip("requires Redis")
    monkeypatch.setattr(get_settings(), "redis_url", url)
    monkeypatch.setattr(get_settings(), "redis_inbox", True)

    async def real():
        with SessionLocal() as db:
            uid = db.scalar(select(User.user_id).where(User.email == "ahmad@example.com"))
            ticks = stream.ticks(uid)
            await asyncio.wait_for(anext(ticks), 3)
            with unit_of_work(db):
                dispatch.notify(db, uid, "PASSWORD_RESET", uid)
            await asyncio.wait_for(anext(ticks), 3)
            await ticks.aclose()

    asyncio.run(real())


def test_concurrent_replay_and_read(client, customer, test_db):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL")
    with SessionLocal() as db:
        uid = db.scalar(select(User.user_id).where(User.email == "ahmad@example.com"))
    key = rows(client, customer)[0]["notification_id"]
    barrier = Barrier(20)

    def request(i):
        barrier.wait(timeout=25)
        result = client.post(BEN, headers=customer, json=data)
        with SessionLocal() as db, unit_of_work(db):
            dispatch.notify(db, uid, "PASSWORD_CHANGED", uid)
        assert client.patch(IN + "/" + key + "/read", headers=customer).status_code == 204
        return result.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        statuses = list(pool.map(request, range(20)))
    assert statuses.count(201) == 1 and statuses.count(409) == 19
    assert len(rows(client, customer)) == 2
    assert len(rows(client, customer, "?unread=true")) == 1
