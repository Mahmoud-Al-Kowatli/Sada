from uuid import UUID

from app.shared.domain.exceptions import DomainError


class CaseError(DomainError):
    pass


def validate_decision(
    status: str, assigned: UUID | None, reviewer_id: UUID, decision: str, rationale: str
) -> None:
    if decision not in ("ACCEPTED", "REJECTED"):
        raise CaseError("INVALID_DECISION", "القرار يجب أن يكون قبول أو رفض")
    if not rationale or len(rationale.strip()) < 5:
        raise CaseError("RATIONALE_REQUIRED", "سبب القرار إلزامي")
    if status != "IN_REVIEW" or assigned != reviewer_id:
        raise CaseError("NOT_CLAIMED", "يجب استلام الحالة قبل اتخاذ القرار")
