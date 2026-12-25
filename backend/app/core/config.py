"""Application settings. Every value can be overridden with an environment variable
(or a .env file next to the backend). Nothing secret is hard-coded for production:
the defaults below are development conveniences only."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="SADA_", extra="ignore", hide_input_in_errors=True
    )

    app_name: str = "Sada Platform API"
    environment: Literal["development", "test", "production"] = (
        "development"  # development | test | production
    )
    debug: bool = True
    business_timezone: str = "UTC"

    # Persistence
    database_url: str = "postgresql+psycopg://sada:sada@localhost:5432/sada"
    queue_assessments: bool = False
    webhook_url: str | None = None
    webhook_secret: str | None = None
    redis_url: str = "redis://localhost:6379/0"

    # Auth
    jwt_secret: str = "dev-only-secret-change-me-before-any-deployment-0123456789"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    session_days: int = 7
    reauth_minutes: int = 5
    redis_inbox: bool = False
    redis_limits: bool = False
    delivery_url: str | None = None
    delivery_token: str | None = None
    totp_key: str | None = None
    pool_size: int = 10
    pool_overflow: int = 15
    pool_timeout: int = 15
    reconciliation_hours: int = 24

    # OTP (simulated in the prototype: the code is returned by the API in dev/test)
    otp_ttl_seconds: int = 300
    otp_dev_echo: bool = True

    # Sada AI service
    ai_service_url: str = "http://localhost:8100"
    ai_timeout_seconds: float = 8.0
    media_url: str | None = None
    media_internal_url: str | None = None
    media_key: str | None = None
    media_secret: str | None = None

    # Audio upload constraints (UC-02)
    audio_max_bytes: int = 10 * 1024 * 1024
    audio_allowed_formats: tuple[str, ...] = ("wav", "flac")

    # Evidence (retained review copies) storage
    model_reports_dir: Path = Path(__file__).resolve().parents[3] / "ai-service" / "reports"
    evidence_key: str | None = None
    evidence_dir: str = "./var/evidence"

    # CORS
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @model_validator(mode="after")
    def validate_environment(self) -> Self:
        from zoneinfo import ZoneInfo

        ZoneInfo(self.business_timezone)
        if (
            min(
                self.pool_size,
                self.pool_timeout,
                self.access_token_minutes,
                self.session_days,
                self.reauth_minutes,
            )
            < 1
            or min(self.pool_overflow, self.reconciliation_hours) < 0
        ):
            raise ValueError("Invalid session, scheduling or pool configuration")
        if self.media_url and (
            not self.media_key
            or not self.media_secret
            or len(self.media_secret) < 32
            or not self.media_url.startswith(("ws://", "wss://"))
            or (
                self.environment == "production"
                and (
                    not self.media_url.startswith("wss://")
                    or self.media_secret.startswith("dev-only-")
                    or self.media_secret == self.jwt_secret
                )
            )
        ):
            raise ValueError("Configure a dedicated media key, secret and secure URL")
        if self.webhook_url and not self.webhook_secret:
            raise ValueError("Set SADA_WEBHOOK_SECRET to enable webhook delivery")
        if self.delivery_url and (not self.delivery_url.startswith("https://") or not self.delivery_token):
            raise ValueError("Delivery requires HTTPS and credentials")
        if self.environment == "production":
            self.redis_limits = True
            if self.webhook_url and not self.webhook_url.startswith("https://"):
                raise ValueError("Configure HTTPS webhook delivery")
            if self.debug or self.otp_dev_echo:
                raise ValueError("Disable debug and development OTP echo in production")
            if len(self.jwt_secret) < 32 or self.jwt_secret.startswith(("dev-only-", "replace-with-")):
                raise ValueError("Configure a dedicated production JWT secret")
            secrets = (self.jwt_secret, self.evidence_key, self.totp_key)
            if (
                any(
                    not key or len(key) < 32 or key.startswith(("dev-only-", "replace-with-"))
                    for key in secrets
                )
                or len(set(secrets)) != 3
            ):
                raise ValueError("Use distinct production keys for JWT, evidence and TOTP")
            url = make_url(self.database_url)
            if url.get_backend_name() != "postgresql" or url.password == "sada":
                raise ValueError("Configure a production PostgreSQL database")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
