"""UC-04 Review Suspicious Case: claim -> evidence -> human decision -> atomic settlement."""

import datetime as dt
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AudioFile, BankAccount, ReviewCase, SupportTicket, Transfer, User
from app.modules.ledger.application import posting as ledger
from app.modules.notifications.application import dispatch as inbox
from app.modules.reviews.domain.policy import CaseError as CaseError
from app.modules.reviews.domain.policy import validate_decision
from app.modules.support.domain.instructions import validate_instruction
from app.modules.transfers.application.settlement import (
    TransferError,
    cancel_held_transfer,
    settle_held_transfer,
)
from app.services.audit import append_audit
from app.services.references import next_reference


def claim_submission(db: Session, ticket_id: UUID, reviewer: User) -> ReviewCase:
    ticket = db.get(SupportTicket, ticket_id, with_for_update=True)
    if not ticket or ticket.status != "SUBMITTED":
        raise CaseError("NOT_SUBMITTED", "الطلب غير متاح للاستلام")
    ticket.status = "PENDING_REVIEW"
    case = ReviewCase(
        reference=next_reference(db, "REV"),
        ticket_id=ticket_id,
        status="OPEN",
        triggered_rules="MANUAL_REVIEW",
    )
    db.add(case)
    db.flush()
    append_audit(db, event_type="OPEN_CASE", entity_type="REVIEW_CASE", entity_id=case.case_id)
    inbox.review(db, ticket, case)
    return claim_case(db, case, reviewer)


def _independent(db: Session, case: ReviewCase, reviewer: User) -> None:
    if case.ticket_id:
        owner = db.scalar(select(SupportTicket.customer_id).where(SupportTicket.ticket_id == case.ticket_id))
        related = db.scalar(
            select(SupportTicket.related_transfer_id).where(SupportTicket.ticket_id == case.ticket_id)
        )
    else:
        related = case.transfer_id
        owner = db.scalar(select(Transfer.initiated_by).where(Transfer.transfer_id == case.transfer_id))
    if (
        related
        and db.scalar(
            select(BankAccount.customer_id)
            .join(Transfer, Transfer.destination_account_id == BankAccount.account_id)
            .where(Transfer.transfer_id == related)
        )
        == reviewer.user_id
    ):
        raise CaseError("SELF_REVIEW", "لا يمكن مراجعة حوالة تخصك")
    if owner is None or owner == reviewer.user_id:
        raise CaseError("SELF_REVIEW", "لا يمكن مراجعة طلبك الشخصي")


def claim_case(db: Session, case: ReviewCase, reviewer: User) -> ReviewCase:
    _independent(db, case, reviewer)
    if case.status == "OPEN":
        case.status = "IN_REVIEW"
        case.assigned_reviewer_id = reviewer.user_id
    elif case.status == "IN_REVIEW" and case.assigned_reviewer_id != reviewer.user_id:
        raise CaseError("CLAIMED_BY_OTHER", "الحالة مستلمة من مراجع آخر")
    elif case.status not in ("OPEN", "IN_REVIEW"):
        raise CaseError("CASE_CLOSED", "الحالة مغلقة")
    append_audit(
        db,
        event_type="CLAIM_CASE",
        entity_type="REVIEW_CASE",
        entity_id=case.case_id,
        actor_user_id=reviewer.user_id,
        details={"reference": case.reference},
    )
    return case


def _apply_instruction(db: Session, ticket: SupportTicket, reviewer: User, rationale: str) -> None:
    if not ticket.consent_at or ticket.status != "PENDING_REVIEW":
        raise CaseError("INCOMPLETE_INSTRUCTION", "يتطلب تنفيذ الطلب تفاصيل محددة وموافقة العميل")
    account = db.get(
        BankAccount,
        ticket.account_id,
        with_for_update=ticket.request_type != "RELEASE_HELD",
        populate_existing=True,
    )
    if not account or account.customer_id != ticket.customer_id or account.status != "ACTIVE":
        raise CaseError("ACCOUNT_INACTIVE", "الحساب غير متاح")
    validate_instruction(
        ticket.request_type,
        ticket.requested_limit,
        ticket.requested_phone,
        ticket.related_transfer_id,
        account.daily_limit,
    )
    if ticket.request_type == "RAISE_LIMIT":
        assert ticket.requested_limit is not None
        account.daily_limit = ticket.requested_limit
    elif ticket.request_type == "UPDATE_CONTACT":
        customer = db.get(User, ticket.customer_id, with_for_update=True)
        assert customer is not None
        customer.contact_phone = ticket.requested_phone
    else:
        original = db.scalar(
            select(ReviewCase).where(ReviewCase.transfer_id == ticket.related_transfer_id).with_for_update()
        )
        transfer = db.get(Transfer, ticket.related_transfer_id, populate_existing=True)
        if (
            not original
            or not transfer
            or transfer.source_account_id != ticket.account_id
            or transfer.status != "HELD"
        ):
            raise CaseError("INVALID_HELD_TRANSFER", "الحوالة غير متاحة للإفراج")
        claim_case(db, original, reviewer)
        decide_case(db, original, reviewer, "ACCEPTED", rationale)
    append_audit(
        db,
        event_type=ticket.request_type,
        entity_type="SUPPORT_TICKET",
        entity_id=ticket.ticket_id,
        actor_user_id=reviewer.user_id,
        details={"reference": ticket.reference},
    )


def decide_case(db: Session, case: ReviewCase, reviewer: User, decision: str, rationale: str) -> ReviewCase:
    _independent(db, case, reviewer)
    validate_decision(case.status, case.assigned_reviewer_id, reviewer.user_id, decision, rationale)
    try:
        # --- one atomic transaction: case + money + ticket + audit ---
        case.status = decision
        case.decision = decision
        case.decision_rationale = rationale.strip()
        case.reviewed_at = dt.datetime.now(dt.timezone.utc)

        if case.transfer_id:
            transfer = db.get(Transfer, case.transfer_id)
            assert transfer is not None
            if decision == "ACCEPTED":
                settle_held_transfer(db, transfer, reviewer.user_id)
            else:
                cancel_held_transfer(db, transfer, reviewer.user_id)

        if case.ticket_id:
            ticket = db.get(SupportTicket, case.ticket_id)
            assert ticket is not None
            if decision == "ACCEPTED":
                _apply_instruction(db, ticket, reviewer, rationale)
            ticket.status = "APPROVED" if decision == "ACCEPTED" else "REJECTED"
            inbox.ticket(db, ticket, ticket.status)
            if decision == "ACCEPTED" and ticket.request_type != "RELEASE_HELD":
                inbox.ticket(
                    db, ticket, "LIMIT_CHANGED" if ticket.request_type == "RAISE_LIMIT" else "CONTACT_CHANGED"
                )
            # retention policy: the retained copy is deleted once the human decision is recorded
            for audio in db.execute(
                select(AudioFile).where(AudioFile.ticket_id == ticket.ticket_id)
            ).scalars():
                if audio.review_copy_status == "RETAINED":
                    db.info.setdefault("evidence_on_commit", []).append(audio.storage_reference)
                    audio.review_copy_status = "DELETED"
                    audio.deleted_at = dt.datetime.now(dt.timezone.utc)

        append_audit(
            db,
            event_type=f"CASE_{decision}",
            entity_type="REVIEW_CASE",
            entity_id=case.case_id,
            actor_user_id=reviewer.user_id,
            details={"reference": case.reference, "rationale": rationale.strip()},
        )
    except (ledger.LedgerError, TransferError) as e:
        raise CaseError(getattr(e, "code", "SETTLEMENT_FAILED"), str(e)) from e
    return case
