"""Operational records that never replace posted ledger entries."""

import datetime as dt
import uuid
from decimal import Decimal

from sqlalchemy import Connection, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.entities import (
    AuditLog,
    BankAccount,
    Delivery,
    LedgerEntry,
    LedgerTransaction,
    ReviewCase,
    SupportTicket,
    Transfer,
    _now,
    _uuid,
)


class OpeningBalance(Base):
    __tablename__ = "opening_balance"
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank_account.account_id"), primary_key=True)
    total: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    frozen: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    origin: Mapped[str] = mapped_column(String(20))


@event.listens_for(BankAccount, "after_insert")
def record_opening(mapper, connection: Connection, account: BankAccount) -> None:
    connection.execute(
        OpeningBalance.__table__.insert().values(
            account_id=account.account_id,
            total=account.available_balance + account.frozen_balance,
            frozen=account.frozen_balance,
            origin="OPENING",
        )
    )


class PaymentRequest(Base):
    __tablename__ = "idempotency_record"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id"), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    response: Mapped[str | None] = mapped_column(Text)
    transfer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transfer.transfer_id"), unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Beneficiary(Base):
    __tablename__ = "beneficiary"
    beneficiary_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("user.user_id"))
    account_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bank_account.account_id"))
    nickname: Mapped[str] = mapped_column(String(80))
    __table_args__ = (UniqueConstraint("customer_id", "account_id", name="uq_saved_destination"),)


class ReconciliationRun(Base):
    __tablename__ = "reconciliation_run"
    run_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("user.user_id"))
    accounts_checked: Mapped[int]
    postings_checked: Mapped[int]
    issue_count: Mapped[int]


class ReconciliationIssue(Base):
    __tablename__ = "reconciliation_issue"
    issue_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=_uuid)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reconciliation_run.run_id"), index=True)
    code: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID]
    expected: Mapped[str] = mapped_column(String(100))
    actual: Mapped[str] = mapped_column(String(100))


Index("uq_posted_transfer", LedgerTransaction.transfer_id, unique=True)
Index("uq_review_transfer", ReviewCase.transfer_id, unique=True)
Index("uq_review_ticket", ReviewCase.ticket_id, unique=True)
Index("ix_transfer_source_time", Transfer.source_account_id, Transfer.created_at, Transfer.transfer_id)
Index("ix_transfer_dest_time", Transfer.destination_account_id, Transfer.created_at, Transfer.transfer_id)
Index("ix_transfer_actor_time", Transfer.initiated_by, Transfer.created_at)
Index("ix_ticket_owner_time", SupportTicket.customer_id, SupportTicket.created_at)
Index("ix_case_all_time", ReviewCase.created_at, ReviewCase.case_id)
Index("ix_ticket_submission", SupportTicket.status, SupportTicket.created_at, SupportTicket.ticket_id)
Index("ix_case_queue", ReviewCase.status, ReviewCase.created_at)
Index("ix_audit_subject_time", AuditLog.entity_id, AuditLog.created_at)
Index("ix_delivery_due", Delivery.state, Delivery.due_at)
Index("ix_ledger_history", LedgerEntry.account_id, LedgerEntry.created_at)
Index("ix_ledger_posted", LedgerTransaction.posted_at, LedgerTransaction.ledger_tx_id)
