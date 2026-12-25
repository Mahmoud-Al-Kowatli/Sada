import datetime as dt
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import case, func, literal, select, true
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import BankAccount, LedgerEntry, LedgerTransaction, Transfer
from app.models.banking import OpeningBalance
from app.shared.domain.calendar import business_window
from app.shared.domain.exceptions import DomainError


def date_bounds(start: dt.date | None, end: dt.date | None) -> tuple[dt.datetime | None, dt.datetime | None]:
    zone = get_settings().business_timezone
    if (start and end and start > end) or (start and start.year < 2) or (end and end.year >= 9999):
        raise DomainError("INVALID_PERIOD", "فترة غير صالحة")
    return (
        business_window(start, zone)[0] if start else None,
        business_window(end, zone)[1] if end else None,
    )


def statement(
    db: Session, owner: UUID, aid: UUID, start: dt.date | None, end: dt.date | None, limit: int, offset: int
) -> dict[str, Any]:
    since, until = date_bounds(start, end)
    account = db.get(BankAccount, aid)
    if not account or account.customer_id != owner:
        raise DomainError("ACCOUNT_NOT_FOUND", "الحساب غير موجود")
    initial = db.get(OpeningBalance, aid)
    if not initial:
        raise DomainError("NO_OPENING", "الرصيد الافتتاحي غير متاح")
    tx = LedgerTransaction
    e = LedgerEntry
    signed = case((e.entry_type == "CREDIT", e.amount), else_=-e.amount)
    order = (tx.posted_at, tx.ledger_tx_id, e.entry_id)
    # The window includes the entire account before date or page filters.
    ledger = (
        select(
            tx.posted_at.label("at"),
            tx.ledger_tx_id.label("id"),
            e.entry_id,
            tx.transaction_type.label("kind"),
            Transfer.reference,
            signed.label("amount"),
            func.sum(signed).over(order_by=order).label("net"),
        )
        .select_from(e)
        .join(tx, tx.ledger_tx_id == e.ledger_tx_id)
        .outerjoin(Transfer, Transfer.transfer_id == tx.transfer_id)
        .where(e.account_id == aid, tx.status == "POSTED")
        .cte("account_history")
    )
    c = ledger.c
    bounds = []
    if since:
        bounds.append(c.at >= since)
    if until:
        bounds.append(c.at < until)
    prior = func.sum(case((c.at < since, c.amount), else_=0)) if since else literal(0)
    totals = select(
        func.sum(c.amount).label("total"), func.count().filter(*bounds).label("n"), prior.label("before")
    ).select_from(ledger)
    if until:
        totals = totals.where(c.at < until)
    agg = totals.subquery()
    page = (
        select(ledger).where(*bounds).order_by(c.at, c.id, c.entry_id).limit(limit).offset(offset).subquery()
    )
    result = db.execute(
        select(agg, page)
        .select_from(agg.outerjoin(page, true()))
        .order_by(page.c.at, page.c.id, page.c.entry_id)
    ).all()
    summary = result[0]

    def money(amount: Decimal) -> str:
        return format(amount, ".2f")

    rows = [
        {
            "posted_at": r.at.replace(tzinfo=dt.UTC).isoformat(),
            "ledger_tx_id": str(r.id),
            "type": r.kind,
            "reference": r.reference,
            "amount": money(r.amount),
            "balance": money(initial.total + r.net),
        }
        for r in result
        if r.id is not None
    ]
    return {
        "account_number": account.account_number,
        "currency": account.currency,
        "opening": money(initial.total + (summary.before or 0)),
        "closing": money(initial.total + (summary.total or 0)),
        "basis": initial.origin,
        "count": summary.n,
        "rows": rows,
    }
