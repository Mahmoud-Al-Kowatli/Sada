"""HTTP endpoints for new banking operations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.db import get_db
from app.models import LedgerTransaction, Transfer, User
from app.models.banking import ReconciliationIssue, ReconciliationRun
from app.modules.accounts.application import commands
from app.modules.ledger.application.reconcile import reconcile
from app.modules.transfers.application.queries import transfer_out

router = APIRouter(tags=["banking"])

admin = require_permission("ledger.reconcile")


class Freeze(BaseModel):
    frozen: bool
    reason: str = Field(min_length=5, max_length=500)


@router.get("/transfers/{transfer_id}", response_model=out.ReceiptOut)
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


@router.post("/admin/reconciliations", response_model=out.RunOut, status_code=201)
def run_check(user: User = Depends(admin)):
    return reconcile(user.user_id)


@router.get("/admin/reconciliations", response_model=list[out.RunOut])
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


@router.get("/admin/reconciliations/{run_id}", response_model=out.ReconciliationOut)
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
