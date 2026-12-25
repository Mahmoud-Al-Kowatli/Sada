from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.risk.domain.policies import RiskDecision
from app.modules.risk.infrastructure import facts


def evaluate_transfer(
    db: Session, *, source_account_id: UUID, destination_account_id: UUID, amount: Decimal, initiated_by: UUID
) -> RiskDecision:
    return facts.transfer_policy(db).evaluate(
        amount,
        new_destination=not facts.has_completed_transfer(db, source_account_id, destination_account_id),
        recent=facts.recent_transfers(db, initiated_by),
    )


def evaluate_sensitive_request(
    db: Session, *, request_type: str, spoof_score: Decimal | None, assessment_status: str, customer_id: UUID
) -> RiskDecision:
    return facts.support_policy(db).evaluate(
        request_type=request_type,
        spoof_score=spoof_score,
        assessment_status=assessment_status,
        has_open_ticket_case=facts.has_open_ticket_case(db, customer_id),
    )
