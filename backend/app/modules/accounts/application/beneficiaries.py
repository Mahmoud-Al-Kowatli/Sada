from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import BankAccount, User
from app.models.banking import Beneficiary
from app.modules.accounts.domain.beneficiary import check_destination, digits, normalized
from app.shared.domain.exceptions import DomainError


def destination(db: Session, owner: UUID, number: str, *, lock: bool = False) -> BankAccount:
    query = (
        select(BankAccount)
        .where(BankAccount.account_number == normalized(number))
        .execution_options(populate_existing=True)
    )
    dest = db.scalar(query.with_for_update(read=True) if lock else query)
    check_destination(owner, dest.customer_id if dest else None, dest.status if dest else None)
    assert dest
    return dest


def saved(
    db: Session, owner: UUID, limit: int, offset: int = 0, q: str = "", key: UUID | None = None
) -> list[dict[str, Any]]:
    query = (
        select(
            Beneficiary.beneficiary_id,
            Beneficiary.nickname,
            BankAccount.account_number,
            BankAccount.currency,
            User.full_name,
        )
        .select_from(Beneficiary)
        .join(BankAccount, BankAccount.account_id == Beneficiary.account_id)
        .join(User, User.user_id == BankAccount.customer_id)
        .where(Beneficiary.customer_id == owner)
    )
    if key:
        query = query.where(Beneficiary.beneficiary_id == key)
    if q.strip():
        query = query.where(
            or_(
                Beneficiary.nickname.icontains(q.strip(), autoescape=True),
                User.full_name.icontains(q.strip(), autoescape=True),
                BankAccount.account_number.contains(digits(q), autoescape=True),
            )
        )
    rows = [
        dict(r)
        for r in db.execute(
            query.order_by(Beneficiary.nickname, Beneficiary.beneficiary_id).offset(offset).limit(limit)
        ).mappings()
    ]
    if key and not rows:
        raise DomainError("NOT_FOUND", "المستفيد غير موجود")
    return rows
