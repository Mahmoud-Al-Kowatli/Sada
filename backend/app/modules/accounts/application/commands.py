from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import BankAccount
from app.models.banking import Beneficiary
from app.modules.accounts.application.beneficiaries import destination
from app.modules.notifications.application import dispatch as inbox
from app.services.audit import append_audit
from app.shared.domain.exceptions import DomainError
from app.shared.infrastructure.unit_of_work import unit_of_work


def save(db: Session, owner: UUID, number: str, nickname: str) -> Beneficiary:
    try:
        with unit_of_work(db):
            dest = destination(db, owner, number, lock=True)
            if not nickname.strip():
                raise DomainError("INVALID_NAME", "أدخل اسم المستفيد")
            account_id = dest.account_id
            item = Beneficiary(customer_id=owner, account_id=dest.account_id, nickname=nickname.strip())
            db.add(item)
            db.flush()
            append_audit(
                db,
                event_type="SAVE_BENEFICIARY",
                entity_type="BENEFICIARY",
                entity_id=item.beneficiary_id,
                actor_user_id=owner,
            )
            return item
    except IntegrityError as exc:
        existing = db.scalar(
            select(Beneficiary.beneficiary_id).where(
                Beneficiary.customer_id == owner, Beneficiary.account_id == account_id
            )
        )
        if existing is not None:
            raise DomainError("BENEFICIARY_EXISTS", "المستفيد مسجّل مسبقاً") from exc
        raise


def modify(db: Session, owner: UUID, key: UUID, nickname: str | None) -> None:
    with unit_of_work(db):
        row = db.get(Beneficiary, key, with_for_update=True)
        if not row or row.customer_id != owner:
            raise DomainError("NOT_FOUND", "المستفيد غير موجود")
        if nickname is None:
            db.delete(row)
        elif nickname.strip():
            row.nickname = nickname.strip()
        else:
            raise DomainError("INVALID_NAME", "أدخل اسم المستفيد")
        append_audit(
            db,
            event_type="REMOVE_BENEFICIARY" if nickname is None else "RENAME_BENEFICIARY",
            entity_type="BENEFICIARY",
            entity_id=key,
            actor_user_id=owner,
        )


def freeze(db: Session, actor: UUID, aid: UUID, enabled: bool, reason: str) -> None:
    with unit_of_work(db):
        acc = db.get(BankAccount, aid, with_for_update=True, populate_existing=True)
        if not acc or acc.status == "CLOSED":
            raise DomainError("ACCOUNT_NOT_FOUND", "الحساب غير متاح")
        if acc.customer_id == actor or len(reason.strip()) < 5:
            raise DomainError("FORBIDDEN", "لا يمكن إجراء التغيير دون مبرر مستقل")
        state = "FROZEN" if enabled else "ACTIVE"
        if acc.status == state:
            return
        acc.status = state
        inbox.notify(db, acc.customer_id, "FROZEN" if enabled else "UNFROZEN", aid, source=uuid4())
        append_audit(
            db,
            event_type="FREEZE_ACCOUNT" if enabled else "UNFREEZE_ACCOUNT",
            entity_type="BANK_ACCOUNT",
            entity_id=aid,
            actor_user_id=actor,
            details={"reason": reason.strip()},
        )
