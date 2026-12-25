from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import BankAccount, User
from app.modules.identity.application import otp
from app.modules.transfers.application.queries import transfer_out
from app.modules.transfers.application.settlement import (
    TransferError,
    execute_transfer,
    precheck,
)
from app.modules.transfers.infrastructure.requests import reserve
from app.schemas import TransferOut
from app.shared.domain.money import Money
from app.shared.infrastructure.unit_of_work import unit_of_work


@dataclass(frozen=True, slots=True)
class TransferRequest:
    source_account_id: UUID
    destination_account_number: str
    amount: Decimal
    note: str | None

    def binding(self) -> str:
        return f"{self.source_account_id}:{self.destination_account_number}:{self.amount:.2f}"


@dataclass(frozen=True, slots=True)
class ExecuteTransfer(TransferRequest):
    otp_id: UUID
    otp_code: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class Challenge:
    destination_name: str
    otp_id: UUID
    duplicate_warning: bool
    dev_otp_code: str | None = field(repr=False)


def _own_account(db: Session, customer: User, account_id: UUID) -> BankAccount:
    account = db.get(BankAccount, account_id)
    if account is None or account.customer_id != customer.user_id:
        raise TransferError("ACCOUNT_NOT_FOUND", "الحساب غير موجود")
    return account


def issue_challenge(db: Session, customer: User, request: TransferRequest) -> Challenge:
    with unit_of_work(db):
        source = _own_account(db, customer, request.source_account_id)
        dest = precheck(
            db, source=source, destination_number=request.destination_account_number, amount=request.amount
        )
        challenge, code = otp.issue_otp(db, customer.user_id, "TRANSFER", binding=request.binding())
        owner = db.get(User, dest.customer_id)
        from app.modules.transfers.application.queries import recent_duplicate

        return Challenge(
            owner.full_name if owner else "",
            challenge.otp_id,
            recent_duplicate(db, source.account_id, dest.account_id, request.amount),
            code,
        )


def execute(db: Session, customer: User, command: ExecuteTransfer, key: str | None = None) -> TransferOut:
    with unit_of_work(db):
        record = (
            reserve(
                db,
                customer.user_id,
                key,
                command.source_account_id,
                command.destination_account_number,
                command.amount,
                command.note,
            )
            if key
            else None
        )
        if record and record.response:
            return TransferOut.model_validate_json(record.response)
        source = _own_account(db, customer, command.source_account_id)
        if otp.verify_otp(db, customer.user_id, command.otp_id, command.otp_code, binding=command.binding()):
            dest = precheck(
                db,
                source=source,
                destination_number=command.destination_account_number,
                amount=command.amount,
                lock=True,
            )
            amount = Money(command.amount, source.currency)
            outcome = execute_transfer(
                db,
                customer=customer,
                source=source,
                destination=dest,
                amount=amount.amount,
                note=command.note,
            )
            result = transfer_out(db, outcome.transfer)
            if record:
                record.response = result.model_dump_json()
                record.transfer_id = result.transfer_id
            return result
        if record:
            db.delete(record)
    # Expiry is a legitimate state transition and must be committed even on rejection.
    raise TransferError("INVALID_OTP", "رمز التحقق غير صحيح أو منتهي الصلاحية")
