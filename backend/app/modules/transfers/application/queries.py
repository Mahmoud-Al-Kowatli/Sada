"""Transfer read model. Project the latest 50 in one query, including incoming transfers."""

import datetime as dt
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.models import BankAccount, ReviewCase, Transfer, User
from app.schemas import TransferOut
from app.shared.domain.exceptions import DomainError


def get_transfer_history(
    db: Session,
    *,
    account_id: UUID,
    customer_id: UUID,
    limit: int = 50,
    offset: int = 0,
    direction: str | None = None,
    since: dt.datetime | None = None,
    until: dt.datetime | None = None,
    transfer_id: UUID | None = None,
) -> list[TransferOut]:
    owner = db.scalar(select(BankAccount.customer_id).where(BankAccount.account_id == account_id))
    if owner != customer_id:
        raise DomainError("ACCOUNT_NOT_FOUND", "الحساب غير موجود")
    # A transfer cannot have the same account on both sides. Merge the two
    # ordered index scans and page the IDs before loading customer details.
    ids = select(Transfer.created_at, Transfer.transfer_id)
    if since:
        ids = ids.where(Transfer.created_at >= since)
    if until:
        ids = ids.where(Transfer.created_at < until)
    if transfer_id:
        ids = ids.where(Transfer.transfer_id == transfer_id)
    order = (Transfer.created_at.desc(), Transfer.transfer_id.desc())
    outgoing = ids.where(Transfer.source_account_id == account_id).order_by(*order)
    incoming = ids.where(Transfer.destination_account_id == account_id).order_by(*order)
    if direction:
        page = (outgoing if direction == "outgoing" else incoming).offset(offset).limit(limit).subquery()
    else:
        # Each side can contribute at most offset + limit rows to the merged page.
        sent = outgoing.limit(offset + limit).subquery()
        received = incoming.limit(offset + limit).subquery()
        combined = select(sent).union_all(select(received)).subquery()
        page = (
            select(combined)
            .order_by(combined.c.created_at.desc(), combined.c.transfer_id.desc())
            .offset(offset)
            .limit(limit)
            .subquery()
        )
    src = aliased(BankAccount)
    sender = aliased(User)
    stmt = (
        select(
            Transfer.transfer_id,
            src.account_number.label("source_account_number"),
            sender.full_name.label("source_name"),
            Transfer.reference,
            Transfer.amount,
            Transfer.status,
            Transfer.note,
            Transfer.created_at,
            Transfer.completed_at,
            BankAccount.account_number.label("destination_account_number"),
            User.full_name.label("destination_name"),
            ReviewCase.reference.label("case_reference"),
            ReviewCase.triggered_rules,
        )
        .select_from(Transfer)
        .join(page, page.c.transfer_id == Transfer.transfer_id)
        .join(src, src.account_id == Transfer.source_account_id)
        .join(sender, sender.user_id == src.customer_id)
        .outerjoin(BankAccount, BankAccount.account_id == Transfer.destination_account_id)
        .outerjoin(User, User.user_id == BankAccount.customer_id)
        .outerjoin(ReviewCase, ReviewCase.transfer_id == Transfer.transfer_id)
        .order_by(page.c.created_at.desc(), page.c.transfer_id.desc())
    )
    return [
        TransferOut.model_validate(
            {
                **row,
                "triggered_rules": row.triggered_rules.split(",") if row.triggered_rules else [],
                "destination_account_number": row.destination_account_number or "",
            }
        )
        for row in db.execute(stmt).mappings()
    ]


def transfer_out(db: Session, t: Transfer) -> TransferOut:
    src = db.get(BankAccount, t.source_account_id)
    dest = db.get(BankAccount, t.destination_account_id)
    dest_user = db.get(User, dest.customer_id) if dest else None
    case = db.execute(select(ReviewCase).where(ReviewCase.transfer_id == t.transfer_id)).scalar_one_or_none()
    assert src is not None
    sender = db.get(User, src.customer_id)
    assert sender is not None
    return TransferOut(
        transfer_id=t.transfer_id,
        source_account_number=src.account_number,
        source_name=sender.full_name,
        reference=t.reference,
        amount=t.amount,
        status=t.status,
        destination_account_number=dest.account_number if dest else "",
        destination_name=dest_user.full_name if dest_user else None,
        note=t.note,
        created_at=t.created_at,
        completed_at=t.completed_at,
        triggered_rules=case.triggered_rules.split(",") if case and case.triggered_rules else [],
        case_reference=case.reference if case else None,
    )


def recent_duplicate(db: Session, source: UUID, dest: UUID, amount: Decimal) -> bool:
    return bool(
        db.scalar(
            select(
                select(Transfer.transfer_id)
                .where(
                    Transfer.source_account_id == source,
                    Transfer.destination_account_id == dest,
                    Transfer.amount == amount,
                    Transfer.status.in_(("HELD", "COMPLETED")),
                    Transfer.created_at >= dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5),
                )
                .exists()
            )
        )
    )
