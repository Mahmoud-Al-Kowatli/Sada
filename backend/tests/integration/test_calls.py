import uuid

import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AudioAssessment
from app.services import ai_client
from tests.integration.test_banking_workflows import submit


@pytest.mark.parametrize("value,level", [(0.9, "high"), (0.7, "medium"), (0.25, "low")])
def test_call_ownership_and_levels(client, customer, reviewer, admin, fake_ai, value, level):
    fake_ai(score=value)
    base = "/api/v1/calls"
    signal = {"sdp": "example session description"}
    assert client.post(base, headers=customer, json={**signal, "consent": False}).status_code == 422
    key = client.post(base, headers=customer, json={**signal, "consent": True}).json()["id"]
    url = base + "/" + key
    assert client.get(base, headers=customer).status_code == 403
    assert client.post(url + "/claim", headers=reviewer).json() == signal
    assert client.post(url + "/claim", headers=admin).status_code == 409
    assert client.get(url, headers=admin).status_code == 404
    assert client.post(url + "/answer", headers=reviewer, json=signal).status_code == 204
    assert client.post(url + "/sample", headers=customer, content=b"test").status_code == 422
    assert client.post(url + "/sample", headers=customer, content=bytes(128000)).status_code == 204
    assert client.get(url, headers=reviewer).json()["score"]["level"] == level
    assert "score" not in client.get(url, headers=customer).json()
    assert client.delete(url, headers=customer).status_code == 204
    assert client.get(url, headers=reviewer).status_code == 404


def test_heatmap_restricted_to_review_and_retention(client, customer, reviewer, fake_ai, monkeypatch):
    fake_ai(score=0.9)
    submit(client, customer, "UPDATE_CONTACT", requested_phone="+966512345678")
    case = client.get("/api/v1/cases", headers=reviewer).json()[0]["case_id"]
    url = "/api/v1/cases/" + case
    assert client.get(url + "/heatmap", headers=customer).status_code == 403
    assert client.get(url + "/heatmap", headers=reviewer).status_code == 404
    key = uuid.uuid4()
    with SessionLocal.begin() as db:
        db.scalar(select(AudioAssessment)).external_id = key
    monkeypatch.setattr(ai_client, "heatmap", lambda external_id: b"fixture" if external_id == key else None)
    assert client.get(url + "/heatmap", headers=reviewer).content == b"fixture"
    client.post(url + "/claim", headers=reviewer)
    client.post(
        url + "/decision", headers=reviewer, json={"decision": "REJECTED", "rationale": "Testing deletion"}
    )
    assert client.get(url + "/heatmap", headers=reviewer).status_code == 404
