"""UC-02 endpoints: submit a sensitive request with a voice confirmation; list my tickets."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.config import get_settings
from app.core.db import get_db
from app.models import BankAccount, SupportTicket, User
from app.modules.support.application.commands import submit_sensitive_request
from app.modules.support.application.queries import ticket_out, ticket_page
from app.schemas import TicketOut
from app.shared.infrastructure.unit_of_work import unit_of_work

customer_only = require_permission("tickets.manage")
router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    account_id: uuid.UUID = Form(...),
    request_type: str = Form(...),
    description: str = Form(..., min_length=5, max_length=2000),
    related_transfer_id: uuid.UUID | None = Form(default=None),
    requested_limit: Decimal | None = Form(default=None, max_digits=18, decimal_places=2),
    requested_phone: str | None = Form(default=None, max_length=16),
    consent: bool = Form(default=False),
    file: UploadFile = File(...),
    user: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    acc = db.get(BankAccount, account_id)
    if acc is None or acc.customer_id != user.user_id:
        raise HTTPException(404, {"code": "ACCOUNT_NOT_FOUND", "message": "الحساب غير موجود"})
    data = file.file.read(get_settings().audio_max_bytes + 1)
    with unit_of_work(db):
        ticket, _, _ = submit_sensitive_request(
            db,
            customer=user,
            account=acc,
            request_type=request_type,
            description=description,
            audio_bytes=data,
            audio_filename=file.filename or "audio",
            related_transfer_id=related_transfer_id,
            requested_limit=requested_limit,
            requested_phone=requested_phone,
            consent=consent,
        )
    return ticket_out(db, ticket)


@router.get("", response_model=list[TicketOut])
def my_tickets(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    user: User = Depends(customer_only),
    db: Session = Depends(get_db),
):
    return ticket_page(db, user.user_id, limit, offset)


@router.get("/{ticket_id}", response_model=TicketOut)
def ticket_detail(ticket_id: uuid.UUID, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    t = db.get(SupportTicket, ticket_id)
    if t is None or t.customer_id != user.user_id:
        raise HTTPException(404, {"code": "TICKET_NOT_FOUND", "message": "التذكرة غير موجودة"})
    return ticket_out(db, t)
