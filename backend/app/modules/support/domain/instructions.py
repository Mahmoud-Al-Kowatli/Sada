"""Validated account changes. No instructions are inferred from a free-text description."""

import re
from decimal import Decimal
from uuid import UUID

from app.shared.domain.exceptions import DomainError


def validate_instruction(
    kind: str, limit: Decimal | None, phone: str | None, transfer_id: UUID | None, current_limit: Decimal
) -> None:
    if kind == "RAISE_LIMIT" and phone is None and transfer_id is None:
        if (
            limit is not None
            and limit.is_finite()
            and current_limit < limit < 10**16
            and limit == limit.quantize(Decimal(".01"))
        ):
            return
        raise DomainError("INVALID_LIMIT", "أدخل حداً أعلى من الحد الحالي بمنزلتين عشريتين كحد أقصى")
    if kind == "UPDATE_CONTACT" and limit is None and transfer_id is None:
        if phone and re.fullmatch(r"\+?[1-9][0-9]{7,14}|0[0-9]{8,14}", phone):
            return
        raise DomainError("INVALID_PHONE", "أدخل رقم هاتف صالحاً")
    if kind == "RELEASE_HELD" and transfer_id and limit is None and phone is None:
        return
    raise DomainError("INVALID_INSTRUCTION", "تفاصيل الطلب غير مكتملة أو غير متوافقة مع نوعه")
