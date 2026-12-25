"""UC-04 endpoints (staff only): queue, claim, evidence, decision, audio playback."""

import datetime as dt
import uuid
from pathlib import Path

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.db import get_db
from app.models import AuditLog, ReviewCase, Transfer, User
from app.modules.reviews.application.commands import claim_case, claim_submission, decide_case
from app.modules.reviews.application.queries import evidence_bundle, queue_page
from app.modules.support.application.commands import read_review_copy
from app.modules.support.application.queries import ticket_out, ticket_page
from app.modules.transfers.application.queries import transfer_out
from app.schemas import CaseDecisionIn, CaseDetailOut, CaseSummaryOut
from app.services import ai_client
from app.services.audit import append_audit
from app.shared.infrastructure.unit_of_work import unit_of_work

router = APIRouter(prefix="/cases", tags=["cases"])
reviewer = require_permission("cases.view")


def _summary(db: Session, c: ReviewCase, b=None) -> CaseSummaryOut:
    b = b or evidence_bundle(db, c)
    subject = b["transfer"] or b["ticket"]
    return CaseSummaryOut(
        case_id=c.case_id,
        reference=c.reference,
        status=c.status,
        subject_type="TRANSFER" if c.transfer_id else "TICKET",
        subject_reference=subject.reference,
        customer_name=b["customer"].full_name if b["customer"] else "",
        triggered_rules=[r for r in c.triggered_rules.split(",") if r],
        spoof_score=b["assessment"].spoof_score if b["assessment"] else None,
        assessment_status=b["assessment"].status if b["assessment"] else None,
        assigned_reviewer_id=c.assigned_reviewer_id,
        created_at=c.created_at,
    )


def _available(audio):
    if audio is None or audio.review_copy_status != "RETAINED" or not Path(audio.storage_reference).is_file():
        return False
    expires = audio.retention_expires_at
    return expires is None or expires.replace(tzinfo=dt.timezone.utc) > dt.datetime.now(dt.timezone.utc)


def _get(db: Session, case_id: uuid.UUID, lock: bool = False) -> ReviewCase:
    c = db.get(ReviewCase, case_id, with_for_update=lock, populate_existing=lock)
    if c is None:
        raise HTTPException(404, {"code": "CASE_NOT_FOUND", "message": "الحالة غير موجودة"})
    return c


@router.get("", response_model=list[CaseSummaryOut])
def queue(
    status: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(reviewer),
    db: Session = Depends(get_db),
):
    return queue_page(db, status, limit, offset)


@router.get("/submitted", response_model=list[out.TicketOut])
def submitted(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(reviewer),
    db: Session = Depends(get_db),
):
    return ticket_page(db, None, limit, offset)


@router.post("/submitted/{ticket_id}/claim", response_model=CaseSummaryOut)
def accept_submission(
    ticket_id: uuid.UUID,
    user: User = Depends(require_permission("cases.claim")),
    db: Session = Depends(get_db),
):
    with unit_of_work(db):
        case = claim_submission(db, ticket_id, user)
    return _summary(db, case)


@router.post("/{case_id}/claim", response_model=CaseSummaryOut)
def claim(
    case_id: uuid.UUID, user: User = Depends(require_permission("cases.claim")), db: Session = Depends(get_db)
):
    c = _get(db, case_id, lock=True)
    with unit_of_work(db):
        claim_case(db, c, user)
    return _summary(db, c)


@router.get("/{case_id}", response_model=CaseDetailOut)
def detail(case_id: uuid.UUID, user: User = Depends(reviewer), db: Session = Depends(get_db)):
    c = _get(db, case_id)
    b = evidence_bundle(db, c)
    s = _summary(db, c, b)
    a = b["assessment"]
    timeline = [
        {
            "at": row.created_at,
            "event": row.event_type,
            "actor": name or "النظام",
            "details": row.event_details,
        }
        for row, name in db.execute(
            select(AuditLog, User.full_name)
            .outerjoin(User, User.user_id == AuditLog.actor_user_id)
            .where(AuditLog.entity_id.in_([x for x in [c.case_id, c.transfer_id, c.ticket_id] if x]))
            .order_by(AuditLog.created_at)
        )
    ]
    return CaseDetailOut(
        **s.model_dump(),
        customer_email=b["customer"].email if b["customer"] else "",
        account_number=b["account"].account_number if b["account"] else "",
        available_balance=b["account"].available_balance if b["account"] else 0,
        frozen_balance=b["account"].frozen_balance if b["account"] else 0,
        transfer=transfer_out(db, b["transfer"])
        if b["transfer"]
        else (
            transfer_out(db, db.get(Transfer, b["ticket"].related_transfer_id))
            if b["ticket"] and b["ticket"].related_transfer_id
            else None
        ),
        ticket=ticket_out(db, b["ticket"]) if b["ticket"] else None,
        assessment={
            "status": a.status,
            "spoof_score": str(a.spoof_score) if a.spoof_score is not None else None,
            "threshold": str(a.threshold) if a.threshold is not None else None,
            "quality_status": a.quality_status,
            "model_version": a.model_version,
            "has_external_id": a.external_id is not None,
            "window_index": a.window_index,
            "processing_time_ms": a.processing_time_ms,
            "assessed_at": a.assessed_at.isoformat(),
        }
        if a
        else None,
        audio_available=_available(b["audio"]),
        decision=c.decision,
        decision_rationale=c.decision_rationale,
        reviewed_at=c.reviewed_at,
        timeline=timeline,
    )


@router.get(
    "/{case_id}/heatmap",
    response_class=Response,
    responses={200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}},
)
def heatmap(
    case_id: uuid.UUID,
    user: User = Depends(require_permission("evidence.read")),
    db: Session = Depends(get_db),
):
    bundle = evidence_bundle(db, _get(db, case_id))
    result = bundle["assessment"]
    png = (
        ai_client.heatmap(result.external_id)
        if result and result.external_id and _available(bundle["audio"])
        else None
    )
    if not png:
        raise HTTPException(404, {"code": "HEATMAP_UNAVAILABLE", "message": "لا تتوفر خريطة لهذا التسجيل"})
    with unit_of_work(db):
        append_audit(
            db,
            event_type="VIEW_HEATMAP",
            entity_type="REVIEW_CASE",
            entity_id=case_id,
            actor_user_id=user.user_id,
        )
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get(
    "/{case_id}/audio",
    response_class=Response,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("audio/wav", "audio/flac")
            }
        }
    },
)
def audio(
    case_id: uuid.UUID,
    user: User = Depends(require_permission("evidence.read")),
    db: Session = Depends(get_db),
):
    """Authorized playback of the retained copy: streamed through the API, never a direct link."""
    c = _get(db, case_id)
    b = evidence_bundle(db, c)
    a = b["audio"]
    if not _available(a):
        raise HTTPException(404, {"code": "AUDIO_UNAVAILABLE", "message": "التسجيل غير متاح"})
    with unit_of_work(db):
        append_audit(
            db,
            event_type="PLAY_AUDIO",
            entity_type="REVIEW_CASE",
            entity_id=c.case_id,
            actor_user_id=user.user_id,
        )
    media = "audio/wav" if a.file_format == "wav" else "audio/flac"
    try:
        return Response(
            read_review_copy(a.storage_reference), media_type=media, headers={"Cache-Control": "no-store"}
        )
    except (OSError, InvalidToken) as exc:
        raise HTTPException(404, {"code": "AUDIO_UNAVAILABLE", "message": "التسجيل غير متاح"}) from exc


@router.post("/{case_id}/decision", response_model=CaseSummaryOut)
def decide(
    case_id: uuid.UUID,
    body: CaseDecisionIn,
    user: User = Depends(require_permission("cases.decide")),
    db: Session = Depends(get_db),
):
    c = _get(db, case_id, lock=True)
    with unit_of_work(db):
        decide_case(db, c, user, body.decision, body.rationale)
    return _summary(db, c)
