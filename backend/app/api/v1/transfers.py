from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.db import get_db
from app.models import User
from app.modules.transfers.application import commands
from app.schemas import TransferExecuteIn, TransferOut, TransferPrecheckIn, TransferPrecheckOut

customer_only = require_permission("transfers.create")
router = APIRouter(prefix="/transfers", tags=["transfers"])


@router.post("/precheck", response_model=TransferPrecheckOut)
def transfer_precheck(
    body: TransferPrecheckIn, user: User = Depends(customer_only), db: Session = Depends(get_db)
) -> TransferPrecheckOut:
    challenge = commands.issue_challenge(db, user, commands.TransferRequest(**body.model_dump()))
    return TransferPrecheckOut(
        ok=True,
        duplicate_warning=challenge.duplicate_warning,
        destination_name=challenge.destination_name,
        otp_id=challenge.otp_id,
        dev_otp_code=challenge.dev_otp_code,
    )


@router.post(
    "", response_model=TransferOut, responses={202: {"model": TransferOut, "description": "Held for review"}}
)
def transfer_execute(
    body: TransferExecuteIn,
    response: Response,
    key: str | None = Header(
        None, alias="Idempotency-Key", min_length=8, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$"
    ),
    user: User = Depends(customer_only),
    db: Session = Depends(get_db),
) -> TransferOut:
    outcome = commands.execute(db, user, commands.ExecuteTransfer(**body.model_dump()), key)
    response.status_code = 202 if outcome.status == "HELD" else 200
    return outcome
