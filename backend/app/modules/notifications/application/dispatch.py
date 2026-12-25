from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BankAccount, ReviewCase, SupportTicket, Transfer, User, UserRole
from app.models.identity import Grant
from app.modules.notifications.domain.events import CATALOG, payload
from app.modules.notifications.infrastructure.repository import persist


def notify(
    db: Session,
    uid: UUID,
    kind: str,
    resource: UUID,
    *,
    source: UUID | None = None,
    reference: str | None = None,
    amount: str | None = None,
    currency: str | None = None,
) -> None:
    if CATALOG[kind].staff:
        raise ValueError("Staff notifications require a permission query")
    persist(db, uid, kind, resource, source or resource, payload(reference, amount, currency))


def broadcast(
    db: Session,
    kind: str,
    resource: UUID,
    *,
    exclude: UUID | None = None,
    reference: str | None = None,
    source: UUID | None = None,
) -> None:
    policy = CATALOG[kind]
    if not policy.staff:
        raise ValueError("Personal notifications require a recipient")
    people = (
        select(UserRole.user_id)
        .join(Grant, UserRole.role_id == Grant.role_id)
        .join(User, User.user_id == UserRole.user_id)
        .where(Grant.permission == policy.permission, User.status == "ACTIVE")
        .distinct()
        .order_by(UserRole.user_id)
    )
    for uid in db.scalars(people):
        if uid != exclude:
            persist(db, uid, kind, resource, source or resource, payload(reference, None, None))


def transfer(db: Session, t: Transfer, kind: str) -> None:
    source = db.get(BankAccount, t.source_account_id)
    assert source

    def send(uid: UUID, event: str) -> None:
        notify(
            db,
            uid,
            event,
            t.transfer_id,
            reference=t.reference,
            amount=format(t.amount, ".2f"),
            currency=source_currency,
        )

    source_currency = source.currency
    send(source.customer_id, kind)
    if kind in ("SENT", "SETTLED", "REVERSED"):
        dest = db.get(BankAccount, t.destination_account_id)
        assert dest
        send(dest.customer_id, "REVERSED" if kind == "REVERSED" else "RECEIVED")


def ticket(db: Session, t: SupportTicket, kind: str) -> None:
    notify(db, t.customer_id, kind, t.ticket_id, reference=t.reference)


def review(db: Session, t: SupportTicket, case: ReviewCase) -> None:
    ticket(db, t, "UNDER_REVIEW")
    broadcast(db, "SUPPORT_REVIEW", case.case_id, exclude=t.customer_id, reference=case.reference)
