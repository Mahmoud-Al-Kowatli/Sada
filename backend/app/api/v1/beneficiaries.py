"""HTTP endpoints for new banking operations."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app import schemas as out
from app.api.deps import require_permission
from app.core.db import get_db
from app.models import User
from app.modules.accounts.application import commands
from app.modules.accounts.application.beneficiaries import saved
from app.modules.identity.infrastructure.limits import throttle

router = APIRouter(tags=["beneficiaries"])
customer = require_permission("beneficiaries.manage")


class Nickname(BaseModel):
    nickname: str = Field(min_length=1, max_length=80)


class SaveBeneficiary(Nickname):
    account_number: str = Field(min_length=6, max_length=34)


@router.get("/beneficiaries", response_model=list[out.BeneficiaryOut])
def beneficiaries(
    user: User = Depends(customer),
    db: Session = Depends(get_db),
    q: str = Query("", max_length=100),
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return saved(db, user.user_id, limit, offset, q)


@router.get("/beneficiaries/{key}", response_model=out.BeneficiaryOut)
def detail(key: UUID, user: User = Depends(customer), db: Session = Depends(get_db)):
    return saved(db, user.user_id, 1, key=key)[0]


@router.post("/beneficiaries", response_model=out.BeneficiarySaved, status_code=201)
def save(body: SaveBeneficiary, user: User = Depends(customer), db: Session = Depends(get_db)):
    throttle("recipient", str(user.user_id), 40)
    row = commands.save(db, user.user_id, body.account_number, body.nickname)
    return {"beneficiary_id": row.beneficiary_id, "nickname": row.nickname}


@router.patch("/beneficiaries/{key}", status_code=204)
def rename(key: UUID, body: Nickname, user: User = Depends(customer), db: Session = Depends(get_db)):
    commands.modify(db, user.user_id, key, body.nickname)


@router.delete("/beneficiaries/{key}", status_code=204)
def remove(key: UUID, user: User = Depends(customer), db: Session = Depends(get_db)):
    commands.modify(db, user.user_id, key, None)
