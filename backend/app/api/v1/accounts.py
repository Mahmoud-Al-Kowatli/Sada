import datetime as dt
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.db import get_db
from app.models import BankAccount, User
from app.modules.accounts.application.beneficiaries import destination
from app.modules.accounts.application.queries import date_bounds
from app.modules.identity.infrastructure.limits import throttle
from app.modules.transfers.application.queries import get_transfer_history
from app.modules.transfers.application.queries import transfer_out as transfer_out
from app.modules.transfers.application.settlement import _today_total
from app.schemas import AccountOut, TransferOut

customer_only = require_permission("accounts.view")
router = APIRouter(prefix="/accounts", tags=["accounts"])


def account_out(db: Session, a: BankAccount) -> AccountOut:
    return AccountOut(
        account_id=a.account_id,
        account_number=a.account_number,
        currency=a.currency,
        available_balance=a.available_balance,
        frozen_balance=a.frozen_balance,
        daily_limit=a.daily_limit,
        daily_used=_today_total(db, a.account_id),
        status=a.status,
    )


@router.get("", response_model=list[AccountOut])
def my_accounts(user: User = Depends(customer_only), db: Session = Depends(get_db)):
    return [account_out(db, a) for a in user.accounts]


@router.get("/{account_id}/transfers", response_model=list[TransferOut])
def account_transfers(
    account_id: uuid.UUID,
    user: User = Depends(require_permission("transfers.view_own", conceal=True)),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    direction: Literal["incoming", "outgoing"] | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
):
    if "CUSTOMER" not in user.role_names():
        raise HTTPException(404, {"code": "ACCOUNT_NOT_FOUND", "message": "الحساب غير موجود"})
    since, until = date_bounds(start, end)
    return get_transfer_history(
        db,
        account_id=account_id,
        customer_id=user.user_id,
        limit=limit,
        offset=offset,
        direction=direction,
        since=since,
        until=until,
    )


@router.get("/lookup/{account_number}", response_model=out.LookupOut)
def lookup(account_number: str, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    """Beneficiary name confirmation shown while typing the destination (UI: 'تم التحقق من الحساب')."""
    throttle("recipient", str(user.user_id), 40)
    acc = destination(db, user.user_id, account_number)
    owner = db.get(User, acc.customer_id)
    return {
        "account_number": acc.account_number,
        "display_name": owner.full_name if owner else "",
        "currency": acc.currency,
    }
