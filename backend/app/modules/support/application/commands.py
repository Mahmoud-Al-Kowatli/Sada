"""UC-02 Submit Sensitive Support Request.

Order of operations mirrors the activity diagram:
validate audio -> create ticket + audio metadata -> store encrypted retained copy ->
request AI assessment -> Risk Engine (with or without the AI result) -> case or SUBMITTED ->
audit -> return reference and status.
"""

import datetime as dt
import hashlib
import os
import struct
import uuid
from decimal import Decimal

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AudioAssessment,
    AudioFile,
    BankAccount,
    Delivery,
    ReviewCase,
    SupportTicket,
    Transfer,
    User,
)
from app.modules.notifications.application import dispatch as inbox
from app.modules.risk.application.evaluate import evaluate_sensitive_request
from app.modules.support.domain.instructions import validate_instruction
from app.services import ai_client
from app.services import settings_store as cfg
from app.services.audit import append_audit
from app.services.references import next_reference
from app.shared.domain.exceptions import DomainError

REQUEST_TYPES = {"RAISE_LIMIT", "RELEASE_HELD", "UPDATE_CONTACT"}


class TicketError(DomainError):
    pass


# ----------------------------------------------------------- audio checks ---
def sniff_format(data: bytes) -> str | None:
    """Return 'wav' / 'flac' from the file header, or None. The extension is not trusted."""
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if len(data) >= 4 and data[:4] == b"fLaC":
        return "flac"
    return None


def wav_duration_seconds(data: bytes) -> Decimal | None:
    """Cheap duration estimate from the WAV header (fmt + data chunk sizes)."""
    try:
        if int.from_bytes(data[4:8], "little") + 8 != len(data):
            return None
        pos = 12
        sample_rate = channels = bits = None
        while pos + 8 <= len(data):
            cid = data[pos : pos + 4]
            size = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
            if pos + 8 + size > len(data):
                return None
            if cid == b"fmt ":
                if size < 16 or sample_rate is not None:
                    return None
                encoding, channels, sample_rate, byte_rate, align, bits = struct.unpack_from(
                    "<HHIIHH", data, pos + 8
                )
                if (
                    encoding != 1
                    or channels not in (1, 2)
                    or not 8000 <= sample_rate <= 192000
                    or bits not in (8, 16, 24, 32)
                    or align != channels * bits // 8
                    or byte_rate != sample_rate * align
                ):
                    return None
            elif cid == b"data" and sample_rate and channels and bits:
                bytes_per_sec = int(sample_rate * channels * bits // 8)
                if size % align or not 3 * bytes_per_sec <= size <= 60 * bytes_per_sec:
                    return None
                return (Decimal(size) / bytes_per_sec).quantize(Decimal("0.01"))
            pos += 8 + size + (size % 2)
    except Exception:
        return None
    return None


def validate_audio(data: bytes, filename: str) -> str:
    s = get_settings()
    if not data:
        raise TicketError("EMPTY_FILE", "الملف فارغ")
    if len(data) > s.audio_max_bytes:
        raise TicketError("FILE_TOO_LARGE", f"حجم الملف يتجاوز {s.audio_max_bytes // (1024 * 1024)} MB")
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    fmt = sniff_format(data)
    if fmt is None or ext not in s.audio_allowed_formats or fmt != ext:
        raise TicketError("UNSUPPORTED_FORMAT", "لم يُرفق ملف صالح: الصيغة غير مدعومة، اختر WAV أو FLAC")
    if fmt == "wav":
        duration = wav_duration_seconds(data)
        if not duration or duration > Decimal("60") or duration < Decimal("3"):
            raise TicketError("INVALID_AUDIO", "ارفع ملفاً صالحاً من 3 إلى 60 ثانية")
    elif len(data) < 42 or data[4] & 127 or data[5:8] != b"\x00\x00\x22":
        raise TicketError("INVALID_AUDIO", "ملف الصوت تالف")
    else:
        stream_info = int.from_bytes(data[18:26], "big")
        rate = stream_info >> 44
        samples = stream_info & ((1 << 36) - 1)
        pos = 4
        for _ in range(128):
            if pos + 4 > len(data):
                raise TicketError("INVALID_AUDIO", "ملف الصوت تالف")
            final = data[pos] & 128
            pos += 4 + int.from_bytes(data[pos + 1 : pos + 4], "big")
            if final:
                break
        if (
            not final
            or pos + 6 > len(data)
            or data[pos] != 255
            or data[pos + 1] & 254 != 248
            or not 8000 <= rate <= 192000
            or not 3 * rate <= samples <= 60 * rate
        ):
            raise TicketError("INVALID_AUDIO", "ارفع ملفاً صالحاً من 3 إلى 60 ثانية")
    return fmt


# --------------------------------------------------------- evidence store ---
def _fernet() -> Fernet:
    s = get_settings()
    key = hashlib.sha256((s.evidence_key or s.jwt_secret).encode()).digest()
    import base64

    return Fernet(base64.urlsafe_b64encode(key))


def store_review_copy(data: bytes, audio_id: uuid.UUID, fmt: str) -> str:
    s = get_settings()
    os.makedirs(s.evidence_dir, exist_ok=True)
    path = os.path.join(s.evidence_dir, f"{audio_id}.{fmt}.enc")
    with open(path, "wb") as f:
        f.write(_fernet().encrypt(data))
    return path


def read_review_copy(path: str) -> bytes:
    with open(path, "rb") as f:
        return _fernet().decrypt(f.read())


def delete_review_copy(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


# --------------------------------------------------------------- use case ---
def submit_sensitive_request(
    db: Session,
    *,
    customer: User,
    account: BankAccount,
    request_type: str,
    description: str,
    audio_bytes: bytes,
    audio_filename: str,
    related_transfer_id: uuid.UUID | None = None,
    requested_limit: Decimal | None = None,
    requested_phone: str | None = None,
    consent: bool = False,
) -> tuple[SupportTicket, AudioAssessment, ReviewCase | None]:
    if request_type not in REQUEST_TYPES:
        raise TicketError("INVALID_REQUEST_TYPE", "نوع الطلب غير معروف")
    fmt = validate_audio(audio_bytes, audio_filename)

    if len(description.strip()) < 5 or account.status != "ACTIVE":
        raise TicketError("INVALID_TICKET", "تحقق من حالة الحساب وتفاصيل الطلب")
    if not consent:
        raise TicketError("CONSENT_REQUIRED", "الموافقة على معالجة الصوت مطلوبة")
    validate_instruction(
        request_type, requested_limit, requested_phone, related_transfer_id, account.daily_limit
    )
    if related_transfer_id:
        transfer = db.get(Transfer, related_transfer_id)
        if not transfer or transfer.source_account_id != account.account_id or transfer.status != "HELD":
            raise TicketError("INVALID_HELD_TRANSFER", "الحوالة المعلقة غير متاحة")
    ticket = SupportTicket(
        requested_limit=requested_limit,
        requested_phone=requested_phone,
        consent_at=dt.datetime.now(dt.timezone.utc),
        reference=next_reference(db, "TKT"),
        customer_id=customer.user_id,
        account_id=account.account_id,
        related_transfer_id=related_transfer_id,
        request_type=request_type,
        description=description,
        status="SUBMITTED",
    )
    db.add(ticket)
    db.flush()

    retention_days = cfg.get_int(db, "audio.retention_days")
    audio = AudioFile(
        ticket_id=ticket.ticket_id,
        storage_reference="",
        file_format=fmt,
        file_size_bytes=len(audio_bytes),
        duration_seconds=wav_duration_seconds(audio_bytes) if fmt == "wav" else None,
        retention_expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=retention_days),
    )
    db.add(audio)
    db.flush()
    audio.storage_reference = store_review_copy(audio_bytes, audio.audio_id, fmt)

    db.info.setdefault("evidence_on_rollback", []).append(audio.storage_reference)
    assessment = AudioAssessment(
        audio_id=audio.audio_id, status="PENDING", quality_status="UNKNOWN", model_version="n/a"
    )
    db.add(assessment)
    db.flush()
    inbox.ticket(db, ticket, "SUBMITTED")
    if get_settings().queue_assessments:
        ticket.status = "ASSESSING"
        db.add(Delivery(kind="assess", subject_id=assessment.assessment_id))
        append_audit(
            db,
            event_type="SUBMIT_SENSITIVE_REQUEST",
            entity_type="SUPPORT_TICKET",
            entity_id=ticket.ticket_id,
            actor_user_id=customer.user_id,
            details={"reference": ticket.reference, "assessment": "PENDING"},
        )
        return ticket, assessment, None
    ai = ai_client.assess_audio(audio_bytes, audio_filename, ticket.reference)
    return finish_assessment(db, ticket, assessment, ai)


def finish_assessment(
    db: Session, ticket: SupportTicket, assessment: AudioAssessment, ai: ai_client.AiAssessment
) -> tuple[SupportTicket, AudioAssessment, ReviewCase | None]:
    queued = ticket.status == "ASSESSING"
    ticket.status = "SUBMITTED"
    assessment.external_id = ai.external_id
    assessment.window_index = ai.window_index
    assessment.status = ai.status
    assessment.spoof_score = ai.spoof_score
    assessment.threshold = cfg.get_decimal(db, "risk.audio_threshold")
    assessment.quality_status = ai.quality_status
    assessment.model_version = ai.model_version
    assessment.processing_time_ms = ai.processing_time_ms
    assessment.assessed_at = dt.datetime.now(dt.timezone.utc)
    request_type = ticket.request_type
    risk = evaluate_sensitive_request(
        db,
        request_type=request_type,
        spoof_score=ai.spoof_score,
        assessment_status=ai.status,
        customer_id=ticket.customer_id,
    )

    case = None
    if risk.manual_review:
        ticket.status = "PENDING_REVIEW"
        case = ReviewCase(
            reference=next_reference(db, "REV"),
            ticket_id=ticket.ticket_id,
            status="OPEN",
            triggered_rules=",".join(risk.triggered_rules),
        )
        db.add(case)
        db.flush()
        append_audit(db, event_type="OPEN_CASE", entity_type="REVIEW_CASE", entity_id=case.case_id)

        inbox.review(db, ticket, case)
    else:
        inbox.broadcast(
            db, "REQUEST_WAITING", ticket.ticket_id, exclude=ticket.customer_id, reference=ticket.reference
        )
    if ai.status == "UNAVAILABLE":
        inbox.broadcast(
            db, "AI_UNAVAILABLE", ticket.ticket_id, exclude=ticket.customer_id, reference=ticket.reference
        )
    append_audit(
        db,
        event_type="ASSESSMENT_FINISHED" if queued else "SUBMIT_SENSITIVE_REQUEST",
        entity_type="SUPPORT_TICKET",
        entity_id=ticket.ticket_id,
        actor_user_id=None if queued else ticket.customer_id,
        details={
            "reference": ticket.reference,
            "request_type": request_type,
            "assessment": ai.status,
            "spoof_score": str(ai.spoof_score) if ai.spoof_score is not None else None,
            "rules": risk.triggered_rules,
            "case": case.reference if case else None,
        },
    )
    return ticket, assessment, case
