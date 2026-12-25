"""Read business facts and current configuration from the caller's transaction."""

import datetime as dt
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ReviewCase, SupportTicket, Transfer
from app.modules.risk.domain.policies import SupportPolicy, TransferPolicy
from app.services import settings_store as cfg


def transfer_policy(db: Session) -> TransferPolicy:
    return TransferPolicy(
        cfg.get_decimal(db, "risk.large_amount_review"),
        cfg.get_decimal(db, "risk.new_destination_review_amount"),
        cfg.get_int(db, "risk.repeated_attempts_count"),
    )


def support_policy(db: Session) -> SupportPolicy:
    return SupportPolicy(
        cfg.get_decimal(db, "risk.audio_threshold"), cfg.get_decimal(db, "risk.audio_alert_threshold")
    )


def has_completed_transfer(db: Session, source: UUID, destination: UUID) -> bool:
    return bool(
        db.scalar(
            select(
                select(Transfer.transfer_id)
                .where(
                    Transfer.source_account_id == source,
                    Transfer.destination_account_id == destination,
                    Transfer.status == "COMPLETED",
                )
                .exists()
            )
        )
    )


def recent_transfers(db: Session, user_id: UUID) -> int:
    window = cfg.get_int(db, "risk.repeated_attempts_window_min")
    since = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=window)
    return (
        db.scalar(
            select(func.count())
            .select_from(Transfer)
            .where(Transfer.initiated_by == user_id, Transfer.created_at >= since)
        )
        or 0
    )


def has_open_ticket_case(db: Session, customer_id: UUID) -> bool:
    stmt = (
        select(ReviewCase.case_id)
        .join(SupportTicket, ReviewCase.ticket_id == SupportTicket.ticket_id)
        .where(SupportTicket.customer_id == customer_id, ReviewCase.status.in_(("OPEN", "IN_REVIEW")))
    )
    return bool(db.scalar(select(stmt.exists())))
