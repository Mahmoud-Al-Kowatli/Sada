"""Reconcile against a consistent snapshot. Financial records are never repaired here."""

import datetime as dt
from collections import Counter, defaultdict
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import BankAccount, LedgerTransaction, Transfer
from app.models.banking import OpeningBalance, ReconciliationIssue, ReconciliationRun
from app.modules.notifications.application import dispatch as inbox
from app.services.audit import append_audit
from app.shared.infrastructure.unit_of_work import unit_of_work


def check(db: Session, actor: UUID | None) -> ReconciliationRun:
    issues: list[ReconciliationIssue] = []

    def flag(code: str, key: UUID, expected: object, actual: object) -> None:
        issues.append(
            ReconciliationIssue(
                code=code, entity_id=key, expected=str(expected)[:100], actual=str(actual)[:100]
            )
        )

    movements: dict[UUID, Decimal] = defaultdict(Decimal)
    frozen: dict[UUID, Decimal] = defaultdict(Decimal)
    postings = {tx.ledger_tx_id: tx for tx in db.scalars(select(LedgerTransaction))}
    originals = {tx.transfer_id: tx for tx in postings.values() if tx.transfer_id}
    reversed_ids = {tx.reversal_of_id for tx in postings.values() if tx.reversal_of_id}
    for tx in postings.values():
        key = tx.ledger_tx_id
        if tx.status != "POSTED":
            flag("INVALID_POSTING", key, "POSTED", tx.status)
            continue
        net = Decimal(0)
        for entry in tx.entries:
            amount = entry.amount if entry.entry_type == "CREDIT" else -entry.amount
            movements[entry.account_id] += amount
            net += amount
        if net or len(tx.entries) < 2:
            flag("UNBALANCED", key, "two or more balanced entries", net)
        if tx.reversal_of_id or tx.transaction_type == "REVERSAL":
            original = postings.get(tx.reversal_of_id) if tx.reversal_of_id else None
            if (
                not original
                or original.reversal_of_id
                or tx.transaction_type != "REVERSAL"
                or Counter((e.account_id, e.amount, e.entry_type) for e in tx.entries)
                != Counter(
                    (e.account_id, e.amount, "DEBIT" if e.entry_type == "CREDIT" else "CREDIT")
                    for e in original.entries
                )
            ):
                flag("INVALID_REVERSAL", key, "mirror of original", "mismatch")
        elif tx.transaction_type == "TRANSFER" and not tx.transfer_id:
            flag("ORPHAN_POSTING", key, "transfer link", "missing")

    for t in db.scalars(select(Transfer)):
        if t.status == "HELD":
            frozen[t.source_account_id] += t.amount
        posted = originals.get(t.transfer_id)
        expected = t.status in {"COMPLETED", "REVERSED"}
        if expected != bool(posted):
            flag("POSTING_MISMATCH", t.transfer_id, expected, bool(posted))
        if posted:
            if posted.transaction_type != "TRANSFER" or Counter(
                (e.account_id, e.entry_type, e.amount) for e in posted.entries
            ) != Counter(
                [(t.source_account_id, "DEBIT", t.amount), (t.destination_account_id, "CREDIT", t.amount)]
            ):
                flag("TRANSFER_MISMATCH", t.transfer_id, "matching accounts and amount", "mismatch")
            if (t.status == "REVERSED") != (posted.ledger_tx_id in reversed_ids):
                flag("REVERSAL_MISMATCH", t.transfer_id, t.status, posted.ledger_tx_id in reversed_ids)

    accounts = 0
    for account, opening in db.execute(select(BankAccount, OpeningBalance).outerjoin(OpeningBalance)):
        accounts += 1
        aid = account.account_id
        if not opening:
            flag("NO_OPENING", aid, "baseline", "missing")
            continue
        if opening.origin == "INFERRED":
            flag("VERIFY_OPENING", aid, "independent confirmation", opening.total)
        total = account.available_balance + account.frozen_balance
        if total != opening.total + movements[aid]:
            flag("BALANCE_MISMATCH", aid, opening.total + movements[aid], total)
        if account.frozen_balance != opening.frozen + frozen[aid]:
            flag("HOLD_MISMATCH", aid, opening.frozen + frozen[aid], account.frozen_balance)
        if (
            min(
                account.frozen_balance,
                account.available_balance,
                opening.frozen,
                opening.total - opening.frozen,
            )
            < 0
        ):
            flag("NEGATIVE_BALANCE", aid, "non-negative", "negative")
    run = ReconciliationRun(
        actor_id=actor, accounts_checked=accounts, postings_checked=len(postings), issue_count=len(issues)
    )
    db.add(run)
    db.flush()
    if issues:
        inbox.broadcast(db, "DISCREPANCY", run.run_id)
    for issue in issues:
        issue.run_id = run.run_id
        db.add(issue)
    append_audit(
        db,
        event_type="RECONCILE",
        entity_type="RECONCILIATION",
        entity_id=run.run_id,
        actor_user_id=actor,
        details={"issues": len(issues)},
    )
    return run


def reconcile(actor: UUID | None = None) -> ReconciliationRun:
    with SessionLocal() as db, unit_of_work(db):
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        else:
            db.execute(text("BEGIN"))
        return check(db, actor)


def reconcile_if_due(hours: int) -> ReconciliationRun | None:
    """One scheduled run per interval across workers. Zero disables the schedule."""
    if hours <= 0:
        return None
    with SessionLocal() as db, unit_of_work(db):
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
            if not db.scalar(text("SELECT pg_try_advisory_xact_lock(72451003)")):
                return None
        else:
            db.execute(text("BEGIN IMMEDIATE"))
        last = db.scalar(
            select(ReconciliationRun.created_at)
            .where(ReconciliationRun.actor_id.is_(None))
            .order_by(ReconciliationRun.created_at.desc())
            .limit(1)
        )
        if last and last.replace(tzinfo=dt.UTC) > dt.datetime.now(dt.UTC) - dt.timedelta(hours=hours):
            return None
        return check(db, None)
