import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import jwt
import pytest

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.models.media import Room
from app.modules.support.application import live_audio as audio
from app.modules.support.application import rooms
from tests.integration.test_inbox_statements import rows

url = "/api/v1/media/rooms"
secret = "test-media-secret-012345678901234567890"


@pytest.fixture
def enabled(monkeypatch):
    cfg = get_settings()
    monkeypatch.setattr(cfg, "media_url", "ws://127.0.0.1:57880")
    monkeypatch.setattr(cfg, "media_key", "local")
    monkeypatch.setattr(cfg, "media_secret", secret)


def test_disabled(client, customer):
    assert not client.get("/api/v1/media/config", headers=customer).json()["enabled"]
    assert client.post(url, headers=customer, json={"consent": True}).status_code == 404


def claims(token):
    return jwt.decode(token, secret, algorithms=["HS256"], issuer="local")["video"]


def start(client, customer):
    response = client.post(url, headers=customer, json={"consent": True})
    assert response.status_code == 200
    data = response.json()
    grant = claims(data["token"])
    assert grant["room"] == rooms.name(UUID(data["id"]))
    assert grant["canPublishSources"] == ["microphone"] and not grant["canPublishData"]
    return UUID(data["id"])


def test_membership_scoring_and_cleanup(client, customer, reviewer, admin, enabled, fake_ai):
    assert client.get("/api/v1/calls", headers=reviewer).status_code == 404
    assert client.post(url, headers=customer, json={"consent": False}).status_code == 422
    key = start(client, customer)
    link = url + "/" + str(key)
    assert client.get(url, headers=customer).status_code == 403
    assert client.post(url, headers=customer, json={"consent": True}).status_code == 409
    assert client.get(url, headers=reviewer).json()[0]["id"] == str(key)
    assert rows(client, reviewer)[0]["event_type"] == "CALL_WAITING"
    worker = uuid4()
    assert audio.leases(worker) == (set(), set())
    assert client.post(link + "/claim", headers=reviewer).status_code == 200
    assert client.post(link + "/claim", headers=admin).status_code == 409
    assert client.delete(link, headers=admin).status_code == 404
    assert not claims(rooms.access(key, "monitor")["token"])["canPublish"]
    assert audio.leases(worker) == ({key}, set())
    assert audio.leases(uuid4()) == (set(), set())

    def beat(h):
        return client.post(link + "/heartbeat", headers=h).raise_for_status().json()["score"]

    assert beat(reviewer)["level"] == "unknown"
    with pytest.raises(ValueError):
        audio.score(key, worker, b"")
    for value, level in [(0.01, "low"), (0.7, "medium"), (0.98, "high"), (None, "unknown")]:
        fake_ai(score=value, status="COMPLETED" if value else "UNAVAILABLE")
        audio.score(key, worker, bytes(audio.WINDOW))
        assert beat(reviewer)["level"] == level
        assert beat(customer) is None
    with SessionLocal.begin() as db:
        db.get(Room, key).lease_until = rooms.now() - dt.timedelta(seconds=1)
    new = uuid4()
    assert audio.leases(new) == ({key}, set())
    audio.score(key, worker, bytes(audio.WINDOW))
    assert client.delete(link, headers=reviewer).status_code == 204
    assert client.post(link + "/heartbeat", headers=customer).status_code == 404
    assert audio.leases(new) == (set(), {key})
    audio.retire(key, new)
    with SessionLocal() as db:
        assert db.get(Room, key) is None


def test_claim_race(test_db, client, customer, reviewer, admin, enabled):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL")
    key = start(client, customer)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda who: client.post(url + "/" + str(key) + "/claim", headers=who).status_code,
                [reviewer, admin],
            )
        )
    assert sorted(results) == [200, 409]


def test_heartbeat_lock_preserves_monitor(test_db, client, customer, reviewer, enabled):
    if test_db.dialect.name != "postgresql":
        pytest.skip("requires PostgreSQL")
    key = start(client, customer)
    assert client.post(url + "/" + str(key) + "/claim", headers=reviewer).status_code == 200
    worker = uuid4()
    assert audio.leases(worker) == ({key}, set())
    with ThreadPoolExecutor(1) as pool:
        with SessionLocal.begin() as heartbeat:
            room = heartbeat.get(Room, key, with_for_update=True)
            room.customer_until = rooms.now() + dt.timedelta(seconds=35)
            renewal = pool.submit(audio.leases, worker)
            with pytest.raises(TimeoutError):
                renewal.result(timeout=0.25)
        assert renewal.result(timeout=5) == ({key}, set())
