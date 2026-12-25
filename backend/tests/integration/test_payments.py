import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.models import BankAccount, LedgerEntry, LedgerTransaction, ReviewCase, Transfer
from app.models.banking import PaymentRequest
from tests.conftest import login
from tests.test_uc01_transfer import _accounts, _precheck

API = "/api/v1"


def challenge(client, customer, amount):
    c = _precheck(client, customer, amount).json()
    return {
        "source_account_id": _accounts(client, customer)[0]["account_id"],
        "destination_account_number": "100058329017",
        "amount": amount,
        "otp_id": c["otp_id"],
        "otp_code": c["dev_otp_code"],
    }


def send(client, customer, body, key="order-111111"):
    return client.post(API + "/transfers", json=body, headers={**customer, "Idempotency-Key": key})


def test_replay_receipt_and_statement(client, customer, admin):
    body = challenge(client, customer, "200")
    bad = {**body, "otp_code": "xxxxxx"}
    assert send(client, customer, bad).status_code == 401
    first = send(client, customer, body)
    assert first.status_code == 200, first.text
    assert send(client, customer, {**body, "amount": "200.00"}).json() == first.json()
    assert send(client, customer, {**body, "amount": "201"}).status_code == 409
    assert _precheck(client, customer, 200).json()["duplicate_warning"]
    url = API + "/accounts/" + body["source_account_id"]
    assert len(client.get(url + "/transfers?direction=incoming", headers=customer).json()) == 0
    assert len(client.get(url + "/transfers?direction=outgoing", headers=customer).json()) == 1
    receipt = API + "/transfers/" + first.json()["transfer_id"]
    tx = client.get(receipt, headers=customer).json()["posting"]
    statement = url + "/statement"
    doc = client.get(statement, headers=customer).json()
    assert (
        doc["opening"] == "24850.00"
        and doc["closing"] == "24650.00"
        and doc["rows"][0]["amount"] == "-200.00"
    )
    other = login(client, "noura@example.com", "Customer#2026")
    assert client.get(statement, headers=other).status_code == 404
    assert client.get(statement + "?format=pdf", headers=customer).content.startswith(b"%PDF")
    assert first.json()["reference"] in client.get(statement + "?format=csv", headers=customer).text
    assert client.post(API + "/admin/ledger/" + tx + "/reverse", headers=admin).status_code == 200
    assert send(client, customer, body).json() == first.json()
    assert client.get(receipt, headers=customer).json()["reversal"]
    doc = client.get(statement + "?limit=1&offset=1", headers=customer).json()
    assert doc["count"] == 2 and doc["closing"] == "24850.00" and doc["rows"][0]["balance"] == doc["closing"]
    tomorrow = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=1)
    assert client.get(statement + "?start=" + str(tomorrow), headers=customer).json()["rows"] == []
    assert client.post(API + "/admin/reconciliations", headers=admin).json()["issue_count"] == 0


def test_detect_discrepancies(client, customer, admin):
    send(client, customer, challenge(client, customer, "5000"))
    send(client, customer, challenge(client, customer, "25"), "order-two")
    url = API + "/admin/reconciliations"
    assert client.post(url, headers=customer).status_code == 403
    assert client.post(url, headers=admin).json()["issue_count"] == 0
    with SessionLocal.begin() as db:
        db.scalar(select(BankAccount).where(BankAccount.frozen_balance > 0)).frozen_balance += 1
        db.scalar(select(LedgerEntry)).amount += 2
    run = client.post(url, headers=admin).json()
    issues = client.get(url + "/" + run["run_id"], headers=admin).json()["issues"]
    assert {"HOLD_MISMATCH", "BALANCE_MISMATCH", "TRANSFER_MISMATCH", "UNBALANCED"} <= {
        i["code"] for i in issues
    }
    assert client.post(url, headers=admin).json()["issue_count"] == len(issues)


def test_beneficiaries_and_freeze(client, customer, admin):
    url = API + "/beneficiaries"
    data = {"account_number": "100058329017", "nickname": "Noura"}
    res = client.post(url, headers=customer, json=data)
    assert res.status_code == 201
    key = res.json()["beneficiary_id"]
    assert client.post(url, headers=customer, json=data).status_code == 409
    assert client.patch(url + "/" + key, headers=customer, json={"nickname": "New"}).status_code == 204
    assert client.get(url, headers=customer).json()[0]["nickname"] == "New"
    assert client.delete(url + "/" + key, headers=customer).status_code == 204
    url = API + "/admin/accounts/" + _accounts(client, customer)[0]["account_id"] + "/freeze"
    for state in (True, False):
        assert (
            client.put(url, headers=admin, json={"frozen": state, "reason": "review requested"}).status_code
            == 204
        )
        assert _precheck(client, customer, 10).status_code == (422 if state else 200)


@pytest.mark.parametrize("amount", ["125.00", "5000.00"])
def test_twenty_attempts_one_operation(test_db, client, customer, amount):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires concurrent connections")
    body = challenge(client, customer, amount)
    barrier = Barrier(20)

    def request(i):
        barrier.wait(20)
        res = send(client, customer, body)
        return res.status_code, res.text

    with ThreadPoolExecutor(max_workers=20) as pool:
        responses = list(pool.map(request, range(20)))
    held = amount == "5000.00"
    assert len(set(responses)) == 1 and responses[0][0] == (202 if held else 200), responses[:2]
    with SessionLocal() as db:
        for model, expected in [
            (Transfer, 1),
            (PaymentRequest, 1),
            (LedgerTransaction, int(not held)),
            (ReviewCase, int(held)),
        ]:
            assert db.scalar(select(func.count()).select_from(model)) == expected
