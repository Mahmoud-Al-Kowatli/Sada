"""Client for the Sada AI service. The platform treats the AI as optional: any failure
(timeout, connection refused, 5xx) becomes an UNAVAILABLE assessment and the request
continues with the non-AI risk rules."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.core.middleware import log_event


class AssessmentPayload(BaseModel):
    assessment_id: UUID | None = None
    max_window_index: int | None = Field(None, ge=-1, le=2147483647)
    status: Literal["COMPLETED", "INVALID_AUDIO", "INSUFFICIENT_QUALITY", "UNAVAILABLE"]
    spoof_score: Decimal | None = Field(None, ge=0, le=1)
    threshold: Decimal | None = Field(None, ge=0, le=1)
    quality_status: str = Field("UNKNOWN", max_length=30)
    model_version: str = Field("n/a", max_length=80)
    processing_time_ms: int = Field(0, ge=0, le=2147483647)

    @model_validator(mode="after")
    def consistent(self):
        if (self.status == "COMPLETED") != (self.spoof_score is not None):
            raise ValueError("inconsistent assessment")
        return self


@dataclass
class AiAssessment:
    status: str  # COMPLETED | INSUFFICIENT_QUALITY | INVALID_AUDIO | UNAVAILABLE
    spoof_score: Decimal | None
    threshold: Decimal | None
    quality_status: str
    model_version: str
    processing_time_ms: int
    external_id: UUID | None = None
    window_index: int | None = None
    detail: str | None = None


def assess_audio(file_bytes: bytes, filename: str, reference: str) -> AiAssessment:
    s = get_settings()
    try:
        with httpx.Client(timeout=s.ai_timeout_seconds) as client:
            r = client.post(
                f"{s.ai_service_url}/v1/assessments",
                files={"file": (filename, file_bytes)},
                data={"reference": reference},
            )
        if r.status_code >= 500:
            log_event("ai_unavailable", status=r.status_code)
            return AiAssessment(
                "UNAVAILABLE", None, None, "UNKNOWN", "n/a", 0, detail=f"ai http {r.status_code}"
            )
        payload = r.json()
        result = AssessmentPayload.model_validate(payload)
        return AiAssessment(
            status=result.status,
            spoof_score=result.spoof_score,
            threshold=result.threshold,
            quality_status=result.quality_status,
            model_version=result.model_version,
            processing_time_ms=result.processing_time_ms,
            external_id=result.assessment_id,
            window_index=result.max_window_index,
            detail=payload.get("detail"),
        )
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log_event("ai_unavailable", reason=type(e).__name__)
        return AiAssessment("UNAVAILABLE", None, None, "UNKNOWN", "n/a", 0, detail=str(e)[:200])


def heatmap(assessment_id: UUID) -> bytes | None:
    settings = get_settings()
    try:
        with httpx.stream(
            "GET",
            f"{settings.ai_service_url}/v1/assessments/{assessment_id}/heatmap.png",
            timeout=settings.ai_timeout_seconds,
        ) as response:
            if (
                response.status_code != 200
                or response.headers.get("content-type", "").split(";")[0] != "image/png"
            ):
                return None
            image = bytearray()
            for part in response.iter_bytes():
                if len(image) + len(part) > 2097152:
                    return None
                image.extend(part)
            if image.startswith(b"\x89PNG\r\n\x1a\n"):
                return bytes(image)
    except httpx.HTTPError:
        pass
    return None
