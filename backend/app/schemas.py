"""Pydantic request/response models (the API contract)."""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


# ------------------------------------------------------------------- auth ---
class RegisterIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(not c.isalnum() for c in v):
            raise ValueError("كلمة المرور يجب أن تحوي رقماً ورمزاً خاصاً")
        return v


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong(cls, v: str) -> str:
        return RegisterIn.password_strength(v)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    totp: str | None = Field(None, pattern="^[0-9]{6}$")


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    roles: list[str]


class UserOut(BaseModel):
    email_verified: bool = False
    mfa_enabled: bool = False
    permissions: list[str] = []
    contact_phone: str | None
    user_id: uuid.UUID
    full_name: str
    email: str
    status: str
    roles: list[str]
    created_at: dt.datetime


# --------------------------------------------------------------- accounts ---
class AccountOut(BaseModel):
    account_id: uuid.UUID
    account_number: str
    currency: str
    available_balance: Decimal
    frozen_balance: Decimal
    daily_limit: Decimal
    daily_used: Decimal = Decimal("0")
    status: str


# -------------------------------------------------------------- transfers ---
class TransferPrecheckIn(BaseModel):
    source_account_id: uuid.UUID
    destination_account_number: str = Field(min_length=6, max_length=34)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    note: str | None = Field(default=None, max_length=140)


class TransferPrecheckOut(BaseModel):
    duplicate_warning: bool = False
    ok: bool
    destination_name: str
    otp_id: uuid.UUID
    dev_otp_code: str | None = None  # only in development


class TransferExecuteIn(TransferPrecheckIn):
    otp_id: uuid.UUID
    otp_code: str = Field(min_length=6, max_length=6)


class TransferOut(BaseModel):
    source_account_number: str
    source_name: str
    transfer_id: uuid.UUID
    reference: str
    amount: Decimal
    status: str
    destination_account_number: str
    destination_name: str | None = None
    note: str | None
    created_at: dt.datetime
    completed_at: dt.datetime | None
    triggered_rules: list[str] = []
    case_reference: str | None = None


# ---------------------------------------------------------------- tickets ---
class TicketOut(BaseModel):
    requested_limit: Decimal | None
    requested_phone: str | None
    related_transfer_id: uuid.UUID | None
    consent_at: dt.datetime | None
    ticket_id: uuid.UUID
    reference: str
    request_type: str
    description: str
    status: str
    created_at: dt.datetime
    assessment_status: str | None = None
    spoof_score: Decimal | None = None
    case_reference: str | None = None


# ------------------------------------------------------------------ cases ---
class CaseSummaryOut(BaseModel):
    case_id: uuid.UUID
    reference: str
    status: str
    subject_type: str  # TRANSFER | TICKET
    subject_reference: str
    customer_name: str
    triggered_rules: list[str]
    spoof_score: Decimal | None = None
    assessment_status: str | None = None
    assigned_reviewer_id: uuid.UUID | None = None
    created_at: dt.datetime


class AssessmentOut(BaseModel):
    status: str
    spoof_score: str | None
    threshold: str | None
    quality_status: str
    model_version: str
    has_external_id: bool
    window_index: int | None
    processing_time_ms: int
    assessed_at: str


class TimelineItem(BaseModel):
    at: dt.datetime
    event: str
    actor: str
    details: str


class CaseDetailOut(CaseSummaryOut):
    customer_email: str
    account_number: str
    available_balance: Decimal
    frozen_balance: Decimal
    transfer: TransferOut | None = None
    ticket: TicketOut | None = None
    assessment: AssessmentOut | None = None
    audio_available: bool = False
    decision: str | None = None
    decision_rationale: str | None = None
    reviewed_at: dt.datetime | None = None
    timeline: list[TimelineItem] = []


class CaseDecisionIn(BaseModel):
    decision: str
    rationale: str = Field(min_length=5, max_length=2000)


# ------------------------------------------------------------------ admin ---
class SettingsOut(BaseModel):
    settings: dict[str, str]


class SettingUpdateIn(BaseModel):
    key: str
    value: str = Field(min_length=1, max_length=255)


class AuditOut(BaseModel):
    audit_id: uuid.UUID
    actor_name: str | None
    event_type: str
    entity_type: str
    entity_id: uuid.UUID
    event_details: str
    created_at: dt.datetime


class ApiError(BaseModel):
    code: str
    message: str


class DeviceOut(BaseModel):
    session_id: uuid.UUID
    device: str
    created_at: dt.datetime
    expires_at: dt.datetime
    current: bool


class EnrollmentOut(BaseModel):
    uri: str


class AcceptedOut(BaseModel):
    accepted: bool


class LookupOut(BaseModel):
    account_number: str
    display_name: str
    currency: str


class BeneficiarySaved(BaseModel):
    beneficiary_id: uuid.UUID
    nickname: str


class BeneficiaryOut(BeneficiarySaved):
    account_number: str
    currency: str
    full_name: str


class StatementEntry(BaseModel):
    transfer_id: uuid.UUID | None
    posted_at: str
    ledger_tx_id: str
    type: str
    reference: str | None
    amount: str
    balance: str


class StatementOut(BaseModel):
    start: dt.date | None
    end: dt.date | None
    timezone: str
    direction: str | None
    period_count: int
    credits: str
    debits: str
    account_number: str
    currency: str
    opening: str
    closing: str
    basis: str
    count: int
    rows: list[StatementEntry]


class ReceiptOut(BaseModel):
    transfer: TransferOut
    posting: uuid.UUID | None
    reversal: uuid.UUID | None
    explanation: str


class RunOut(BaseModel):
    run_id: uuid.UUID
    actor_id: uuid.UUID | None
    created_at: dt.datetime
    accounts_checked: int
    postings_checked: int
    issue_count: int


class IssueOut(BaseModel):
    issue_id: uuid.UUID
    run_id: uuid.UUID
    entity_id: uuid.UUID
    code: str
    expected: str
    actual: str


class ReconciliationOut(BaseModel):
    run: RunOut
    issues: list[IssueOut]


class RolesOut(BaseModel):
    user_id: uuid.UUID
    roles: list[str]


class AdminUserOut(RolesOut):
    full_name: str
    email: str
    status: str


class LedgerLine(BaseModel):
    account_id: uuid.UUID
    entry_type: str
    amount: str


class ReversalOut(BaseModel):
    ledger_tx_id: uuid.UUID
    reversal_of_id: uuid.UUID | None


class LedgerOut(ReversalOut):
    transaction_type: str
    status: str
    transfer_id: uuid.UUID | None
    posted_at: dt.datetime | None
    entries: list[LedgerLine]


class SecurityEventOut(BaseModel):
    event_id: uuid.UUID
    user_id: uuid.UUID | None
    event: str
    created_at: dt.datetime


class WebhookOut(BaseModel):
    event_id: uuid.UUID
    subject_id: uuid.UUID
    received_at: dt.datetime
    kind: str


class CallOut(BaseModel):
    id: uuid.UUID


class WaitingOut(CallOut):
    name: str


class SignalOut(BaseModel):
    sdp: str | None


class ScoreOut(BaseModel):
    level: Literal["low", "medium", "high", "unknown"]
    value: float | None
    model: str
    status: str


class StatusOut(BaseModel):
    score: ScoreOut | None


class Notice(BaseModel):
    notification_id: uuid.UUID
    event_type: str
    category: str
    priority: str
    resource_type: str
    resource_id: uuid.UUID
    payload: dict[str, str]
    created_at: dt.datetime
    read_at: dt.datetime | None


class Inbox(BaseModel):
    items: list[Notice]
    next_cursor: uuid.UUID | None


class Unread(BaseModel):
    count: int


class Job(BaseModel):
    event_id: uuid.UUID
    kind: str
    state: str
    due_at: dt.datetime
    updated_at: dt.datetime | None
    attempts: int
    retries: int
    failure: str | None


class WorkerOut(BaseModel):
    worker_id: uuid.UUID
    seen_at: dt.datetime
    mode: str
    healthy: bool


class JobPage(BaseModel):
    items: list[Job]
    counts: dict[str, int]
    workers: list[WorkerOut]


class MediaConfig(BaseModel):
    enabled: bool


class RoomAccess(BaseModel):
    id: uuid.UUID
    url: str
    token: str


class RoomStatus(StatusOut):
    claimed: bool
