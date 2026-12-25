from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AudioAssessment, AudioFile, BankAccount, ReviewCase, SupportTicket, Transfer, User
from app.modules.support.application.queries import with_assessment
from app.schemas import CaseSummaryOut


def evidence_bundle(db: Session, case: ReviewCase) -> dict[str, Any]:
    """Everything the reviewer screen shows in one place."""
    out: dict[str, Any] = {
        "case": case,
        "transfer": None,
        "ticket": None,
        "audio": None,
        "assessment": None,
        "customer": None,
        "account": None,
    }
    if case.transfer_id:
        t = db.get(Transfer, case.transfer_id)
        assert t is not None
        out["transfer"] = t
        out["account"] = db.get(BankAccount, t.source_account_id)
        out["customer"] = db.get(User, t.initiated_by)
    if case.ticket_id:
        tk = db.get(SupportTicket, case.ticket_id)
        assert tk is not None
        out["ticket"] = tk
        out["account"] = db.get(BankAccount, tk.account_id)
        out["customer"] = db.get(User, tk.customer_id)
        audio = (
            db.execute(
                select(AudioFile)
                .where(AudioFile.ticket_id == tk.ticket_id)
                .order_by(AudioFile.created_at.desc(), AudioFile.audio_id.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        out["audio"] = audio
        if audio:
            out["assessment"] = (
                db.execute(
                    select(AudioAssessment)
                    .where(AudioAssessment.audio_id == audio.audio_id)
                    .order_by(AudioAssessment.assessed_at.desc(), AudioAssessment.assessment_id.desc())
                    .limit(1)
                )
                .scalars()
                .first()
            )
    return out


def queue_page(db: Session, status: str | None, limit: int, offset: int) -> list[CaseSummaryOut]:
    ids = select(ReviewCase.case_id, ReviewCase.created_at)
    if status:
        ids = ids.where(ReviewCase.status == status)
    page = (
        ids.order_by(ReviewCase.created_at.desc(), ReviewCase.case_id.desc())
        .limit(limit)
        .offset(offset)
        .subquery()
    )
    stmt = with_assessment(
        select(
            ReviewCase,
            func.coalesce(Transfer.reference, SupportTicket.reference),
            User.full_name,
            AudioAssessment.spoof_score,
            AudioAssessment.status,
        )
        .select_from(ReviewCase)
        .join(page, page.c.case_id == ReviewCase.case_id)
        .outerjoin(Transfer, Transfer.transfer_id == ReviewCase.transfer_id)
        .outerjoin(SupportTicket, SupportTicket.ticket_id == ReviewCase.ticket_id)
        .outerjoin(User, User.user_id == func.coalesce(Transfer.initiated_by, SupportTicket.customer_id))
    )
    rows = db.execute(stmt.order_by(page.c.created_at.desc(), page.c.case_id.desc()))
    return [
        CaseSummaryOut(
            case_id=c.case_id,
            reference=c.reference,
            status=c.status,
            subject_type="TRANSFER" if c.transfer_id else "TICKET",
            subject_reference=ref,
            customer_name=name or "",
            triggered_rules=[r for r in c.triggered_rules.split(",") if r],
            spoof_score=score,
            assessment_status=assessment,
            assigned_reviewer_id=c.assigned_reviewer_id,
            created_at=c.created_at,
        )
        for c, ref, name, score, assessment in rows
    ]
