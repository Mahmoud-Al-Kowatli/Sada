"""HTTP endpoints for new banking operations."""

import datetime as dt
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.db import get_db
from app.models import BankAccount, LedgerTransaction, Transfer, User
from app.models.banking import Beneficiary, ReconciliationIssue, ReconciliationRun
from app.modules.accounts.application import commands, queries
from app.modules.accounts.infrastructure.export import export
from app.modules.ledger.application.reconcile import reconcile
from app.modules.transfers.application.queries import transfer_out

router = APIRouter(tags=["banking"])
customer = require_permission("beneficiaries.manage")
admin = require_permission("ledger.reconcile")


class Nickname(BaseModel):
    nickname: str = Field(min_length=1, max_length=80)


class SaveBeneficiary(Nickname):
    account_number: str = Field(min_length=6, max_length=34)


class Freeze(BaseModel):
    frozen: bool
    reason: str = Field(min_length=5, max_length=500)


@router.get("/beneficiaries")
def beneficiaries(
    user: User = Depends(customer),
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return [
        dict(row)
        for row in db.execute(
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
            .where(Beneficiary.customer_id == user.user_id)
            .order_by(Beneficiary.nickname, Beneficiary.beneficiary_id)
            .offset(offset)
            .limit(limit)
        ).mappings()
    ]


@router.post("/beneficiaries", status_code=201)
def save(body: SaveBeneficiary, user: User = Depends(customer), db: Session = Depends(get_db)):
    row = commands.save(db, user.user_id, body.account_number, body.nickname)
    return {"beneficiary_id": row.beneficiary_id, "nickname": row.nickname}


@router.patch("/beneficiaries/{key}", status_code=204)
def rename(key: UUID, body: Nickname, user: User = Depends(customer), db: Session = Depends(get_db)):
    commands.modify(db, user.user_id, key, body.nickname)


@router.delete("/beneficiaries/{key}", status_code=204)
def remove(key: UUID, user: User = Depends(customer), db: Session = Depends(get_db)):
    commands.modify(db, user.user_id, key, None)


@router.get("/accounts/{account_id}/statement")
def statement(
    account_id: UUID,
    start: dt.date | None = None,
    end: dt.date | None = None,
    format: Literal["json", "csv", "pdf"] = "json",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_permission("accounts.view")),
    db: Session = Depends(get_db),
):
    doc = queries.statement(
        db,
        user.user_id,
        account_id,
        start,
        end,
        limit if format == "json" else 10000,
        offset if format == "json" else 0,
    )
    if format == "json":
        return doc
    if doc["count"] > 10000:
        raise HTTPException(422, {"code": "NARROW_PERIOD", "message": "اختر فترة أقصر"})
    return Response(
        export(doc, format),
        headers={"Content-Disposition": f'attachment; filename="statement.{format}"'},
        media_type="text/csv" if format == "csv" else "application/pdf",
    )


@router.get("/transfers/{transfer_id}")
def receipt(
    transfer_id: UUID,
    user: User = Depends(require_permission("transfers.view_own")),
    db: Session = Depends(get_db),
):
    t = db.get(Transfer, transfer_id)
    if not t or not any(
        a.account_id in (t.source_account_id, t.destination_account_id) for a in user.accounts
    ):
        raise HTTPException(404)
    original = db.scalar(
        select(LedgerTransaction.ledger_tx_id).where(LedgerTransaction.transfer_id == transfer_id)
    )
    reversal = (
        db.scalar(select(LedgerTransaction.ledger_tx_id).where(LedgerTransaction.reversal_of_id == original))
        if original
        else None
    )
    return {
        "transfer": transfer_out(db, t),
        "posting": original,
        "reversal": reversal,
        "explanation": {
            "HELD": "المبلغ محجوز بانتظار مراجعة الموظف",
            "CANCELLED": "رُفض التحويل وأعيد المبلغ المتاح",
            "REVERSED": "عُكس القيد وأعيد المبلغ إلى الحساب المصدر",
            "COMPLETED": "تم ترحيل التحويل",
        }[t.status],
    }


@router.put("/admin/accounts/{account_id}/freeze", status_code=204)
def freeze(
    account_id: UUID,
    body: Freeze,
    user: User = Depends(require_permission("accounts.freeze", recent=True)),
    db: Session = Depends(get_db),
):
    commands.freeze(db, user.user_id, account_id, body.frozen, body.reason)


@router.post("/admin/reconciliations", status_code=201)
def run_check(user: User = Depends(admin)):
    return reconcile(user.user_id)


@router.get("/admin/reconciliations")
def runs(
    user: User = Depends(admin),
    db: Session = Depends(get_db),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return list(
        db.scalars(
            select(ReconciliationRun)
            .order_by(ReconciliationRun.created_at.desc(), ReconciliationRun.run_id.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@router.get("/admin/reconciliations/{run_id}")
def issues(
    run_id: UUID,
    user: User = Depends(admin),
    db: Session = Depends(get_db),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    run = db.get(ReconciliationRun, run_id)
    if not run:
        raise HTTPException(404)
    return {
        "run": run,
        "issues": list(
            db.scalars(
                select(ReconciliationIssue)
                .where(ReconciliationIssue.run_id == run_id)
                .order_by(ReconciliationIssue.issue_id)
                .offset(offset)
                .limit(limit)
            )
        ),
    }
