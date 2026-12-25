from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, lazyload

from app.core.config import get_settings
from app.models import AuditLog, LedgerTransaction, ReviewCase, Role, Transfer, User
from app.models.identity import Grant, SecurityEvent
from app.schemas import AuditOut
from app.shared.domain.calendar import today


def stats(db: Session) -> dict[str, int]:
    start, end = today(get_settings().business_timezone)
    cases = db.execute(
        select(
            func.count().filter(ReviewCase.status == "OPEN"),
            func.count().filter(ReviewCase.status == "IN_REVIEW"),
            *(
                func.count().filter(
                    ReviewCase.status == status, ReviewCase.reviewed_at >= start, ReviewCase.reviewed_at < end
                )
                for status in ("ACCEPTED", "REJECTED")
            ),
        )
    ).one()
    transfers = db.execute(
        select(*(func.count().filter(Transfer.status == status) for status in ("COMPLETED", "HELD"))).where(
            Transfer.created_at >= start, Transfer.created_at < end
        )
    ).one()
    keys = ("open_cases", "in_review", "accepted_today", "rejected_today", "completed_today", "held_today")
    return dict(zip(keys, (*cases, *transfers), strict=True))


def users(db: Session, limit: int, offset: int, search: str = "") -> list[dict[str, Any]]:
    return [
        {
            "user_id": u.user_id,
            "full_name": u.full_name,
            "email": u.email,
            "status": u.status,
            "roles": u.role_names(),
        }
        for u in db.execute(
            select(User)
            .where(
                User.full_name.icontains(search, autoescape=True)
                | User.email.icontains(search, autoescape=True)
            )
            .options(lazyload(User.accounts))
            .order_by(User.created_at, User.user_id)
            .limit(limit)
            .offset(offset)
        ).scalars()
    ]


def audit(db: Session, limit: int, offset: int) -> list[AuditOut]:
    rows = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.user_id == AuditLog.actor_user_id)
        .order_by(AuditLog.created_at.desc(), AuditLog.audit_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        AuditOut(
            audit_id=r.audit_id,
            actor_name=name,
            event_type=r.event_type,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            event_details=r.event_details,
            created_at=r.created_at,
        )
        for r, name in rows
    ]


def ledger_view(db: Session, limit: int, offset: int) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(LedgerTransaction)
        .order_by(LedgerTransaction.created_at.desc(), LedgerTransaction.ledger_tx_id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        {
            "ledger_tx_id": t.ledger_tx_id,
            "transaction_type": t.transaction_type,
            "status": t.status,
            "transfer_id": t.transfer_id,
            "reversal_of_id": t.reversal_of_id,
            "posted_at": t.posted_at,
            "entries": [
                {"account_id": e.account_id, "entry_type": e.entry_type, "amount": str(e.amount)}
                for e in t.entries
            ],
        }
        for t in rows
    ]


def security_events(db: Session, limit: int, offset: int) -> list[SecurityEvent]:
    return list(
        db.scalars(
            select(SecurityEvent)
            .order_by(SecurityEvent.created_at.desc(), SecurityEvent.event_id.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def permissions(db: Session) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name, permission in db.execute(
        select(Role.role_name, Grant.permission).join(Grant).order_by(Role.role_name, Grant.permission)
    ):
        result.setdefault(name, []).append(permission)
    return result
