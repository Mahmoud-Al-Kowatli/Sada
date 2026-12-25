from app.services import ai_client
from tests.integration.test_banking_workflows import submit
from tests.test_uc01_transfer import _execute, _precheck
from tests.test_uc02_uc04_cases import _submit


def test_audio_and_customer_permissions(client, reviewer, customer):
    assert client.get("/api/v1/accounts", headers=reviewer).status_code == 403
    assert client.get("/api/v1/tickets", headers=reviewer).status_code == 403
    assert submit(client, customer, "UPDATE_CONTACT", consent="false").json()["code"] == "CONSENT_REQUIRED"
    assert _submit(client, customer, data=b"RIFF0000WAVE").json()["code"] == "INVALID_AUDIO"
    assert _submit(client, customer, filename="demo.flac", data=b"fLaC").json()["code"] == "INVALID_AUDIO"


def test_five_mismatches_lock_challenge(client, customer):
    pre = _precheck(client, customer, 100).json()
    code = pre["dev_otp_code"]
    for _ in range(5):
        assert _execute(client, customer, 200, pre["otp_id"], code).status_code == 401
    assert _execute(client, customer, 100, pre["otp_id"], code).status_code == 401


def test_bad_ai_output_fails_soft(monkeypatch):
    def bad(*args, **kwargs):
        return ai_client.httpx.Response(200, json={"status": "COMPLETED", "spoof_score": 3})

    monkeypatch.setattr(ai_client.httpx.Client, "post", bad)
    assert ai_client.assess_audio(b"test", "test.wav", "ref").status == "UNAVAILABLE"
