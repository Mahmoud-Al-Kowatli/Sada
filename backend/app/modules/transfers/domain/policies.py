from decimal import Decimal

from app.shared.domain.exceptions import DomainError


class TransferError(DomainError):
    pass


def validate_funds(
    *,
    amount: Decimal,
    available: Decimal,
    used: Decimal,
    limit: Decimal,
    source_active: bool,
    destination_active: bool,
    same_currency: bool,
) -> None:
    if not amount.is_finite() or amount <= 0:
        raise TransferError("INVALID_AMOUNT", "المبلغ يجب أن يكون أكبر من صفر")
    if not same_currency:
        raise TransferError("CURRENCY_MISMATCH", "عملة الحساب المستفيد مختلفة")
    if not source_active:
        raise TransferError("ACCOUNT_INACTIVE", "الحساب غير نشط")
    if not destination_active:
        raise TransferError("DESTINATION_INACTIVE", "حساب المستفيد غير نشط")
    if available < amount:
        raise TransferError("INSUFFICIENT_BALANCE", "الرصيد المتاح غير كافٍ")
    if used + amount > limit:
        raise TransferError("DAILY_LIMIT_EXCEEDED", "تجاوزت الحد اليومي للتحويل")
