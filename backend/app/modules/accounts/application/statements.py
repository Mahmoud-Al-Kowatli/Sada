import datetime as dt
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, literal, select, true
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.models import BankAccount, LedgerEntry, LedgerTransaction, Transfer
from app.models.banking import OpeningBalance
from app.modules.accounts.application.queries import date_bounds
from app.shared.domain.exceptions import DomainError


def period(
    preset: str | None, start: dt.date | None, end: dt.date | None
) -> tuple[dt.date | None, dt.date | None]:
    if not preset:
        return start, end
    if start or end:
        raise DomainError("INVALID_PERIOD", "فترة غير صالحة")
    today = dt.datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    if preset == "month":
        return today.replace(day=1), today
    if preset == "previous":
        last = today.replace(day=1) - dt.timedelta(days=1)
        return last.replace(day=1), last
    return today - dt.timedelta(days={"today": 0, "week": 6, "thirty": 29}[preset]), today


def statement(
    db: Session,
    owner: UUID,
    aid: UUID,
    start: dt.date | None,
    end: dt.date | None,
    limit: int,
    offset: int,
    direction: str | None = None,
) -> dict[str, Any]:
    since, until = date_bounds(start, end)
    account = db.get(BankAccount, aid)
    if not account or account.customer_id != owner:
        raise DomainError("ACCOUNT_NOT_FOUND", "الحساب غير موجود")
    initial = db.get(OpeningBalance, aid)
    if not initial:
        raise DomainError("NO_OPENING", "الرصيد الافتتاحي غير متاح")
    tx = LedgerTransaction
    original = aliased(LedgerTransaction)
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
            Transfer.transfer_id,
            signed.label("amount"),
            func.sum(signed).over(order_by=order).label("net"),
        )
        .select_from(e)
        .join(tx, tx.ledger_tx_id == e.ledger_tx_id)
        .outerjoin(original, original.ledger_tx_id == tx.reversal_of_id)
        .outerjoin(Transfer, Transfer.transfer_id == func.coalesce(tx.transfer_id, original.transfer_id))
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
    visible = bounds.copy()
    if direction:
        visible.append(c.amount > 0 if direction == "incoming" else c.amount < 0)
    totals = select(
        func.sum(c.amount).filter(*bounds, c.amount > 0).label("credits"),
        func.sum(-c.amount).filter(*bounds, c.amount < 0).label("debits"),
        func.count().filter(*bounds).label("period_count"),
        func.sum(c.amount).label("total"),
        func.count().filter(*visible).label("n"),
        prior.label("before"),
    ).select_from(ledger)
    if until:
        totals = totals.where(c.at < until)
    agg = totals.subquery()
    page = (
        select(ledger).where(*visible).order_by(c.at, c.id, c.entry_id).limit(limit).offset(offset).subquery()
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
            "transfer_id": r.transfer_id,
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
        "start": start,
        "end": end,
        "timezone": get_settings().business_timezone,
        "credits": money(summary.credits or Decimal(0)),
        "debits": money(summary.debits or Decimal(0)),
        "period_count": summary.period_count,
        "direction": direction,
        "count": summary.n,
        "rows": rows,
    }
