from typing import TypeVarTuple
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models import AudioAssessment, AudioFile, ReviewCase, SupportTicket
from app.schemas import TicketOut

Cols = TypeVarTuple("Cols")


def with_assessment(stmt: Select[*Cols]) -> Select[*Cols]:
    audio = (
        select(AudioFile.audio_id)
        .where(AudioFile.ticket_id == SupportTicket.ticket_id)
        .order_by(AudioFile.created_at.desc(), AudioFile.audio_id.desc())
        .limit(1)
        .correlate(SupportTicket)
        .scalar_subquery()
    )
    assessment = (
        select(AudioAssessment.assessment_id)
        .where(AudioAssessment.audio_id == audio)
        .order_by(AudioAssessment.assessed_at.desc(), AudioAssessment.assessment_id.desc())
        .limit(1)
        .correlate(SupportTicket)
        .scalar_subquery()
    )
    return stmt.outerjoin(AudioAssessment, AudioAssessment.assessment_id == assessment)


def ticket_page(
    db: Session, customer: UUID | None, limit: int, offset: int, *, key: UUID | None = None
) -> list[TicketOut]:
    stmt = with_assessment(
        select(SupportTicket, AudioAssessment.status, AudioAssessment.spoof_score, ReviewCase.reference)
        .select_from(SupportTicket)
        .outerjoin(ReviewCase, ReviewCase.ticket_id == SupportTicket.ticket_id)
    )
    if customer is None:
        stmt = stmt.where(SupportTicket.status == "SUBMITTED").order_by(SupportTicket.created_at)
    else:
        stmt = stmt.where(SupportTicket.customer_id == customer).order_by(SupportTicket.created_at.desc())
    if key:
        stmt = stmt.where(SupportTicket.ticket_id == key)
    return [
        TicketOut(
            ticket_id=t.ticket_id,
            requested_limit=t.requested_limit,
            requested_phone=t.requested_phone,
            related_transfer_id=t.related_transfer_id,
            consent_at=t.consent_at,
            reference=t.reference,
            request_type=t.request_type,
            description=t.description,
            status=t.status,
            created_at=t.created_at,
            assessment_status=status,
            spoof_score=score,
            case_reference=case_ref,
        )
        for t, status, score, case_ref in db.execute(
            stmt.order_by(SupportTicket.ticket_id).limit(limit).offset(offset)
        )
    ]


def ticket_out(db: Session, t: SupportTicket) -> TicketOut:
    return ticket_page(db, t.customer_id, 1, 0, key=t.ticket_id)[0]
