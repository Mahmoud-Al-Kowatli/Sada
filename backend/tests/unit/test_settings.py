import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_defaults_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production", otp_dev_echo=True)
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None, environment="production", debug=False, otp_dev_echo=False, jwt_secret="short"
        )
    settings = Settings(
        _env_file=None,
        environment="production",
        debug=False,
        otp_dev_echo=False,
        jwt_secret="a" * 40,
        evidence_key="e" * 40,
        totp_key="t" * 40,
        database_url="postgresql+psycopg://user:example@db/sada",
    )
    assert not settings.otp_dev_echo


@pytest.mark.parametrize(
    "overrides",
    [
        {"debug": True},
        {"totp_key": None},
        {"evidence_key": None},
        {"evidence_key": "s" * 40},
        {"pool_size": 0},
        {"reconciliation_hours": -1},
        {"jwt_secret": "replace-with-a-long-random-string"},
        {"database_url": "sqlite://"},
        {"database_url": "postgresql+psycopg://sada:sada@postgres/sada"},
    ],
)
def test_production_rejects_unsafe_configuration(overrides):
    options = dict(
        environment="production",
        otp_dev_echo=False,
        debug=False,
        jwt_secret="s" * 40,
        evidence_key="e" * 40,
        totp_key="t" * 40,
        database_url="postgresql+psycopg://user:example@db/sada",
    )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **(options | overrides))
