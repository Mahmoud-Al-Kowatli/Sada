import uuid
from decimal import Decimal


class LedgerError(Exception):
    code = "LEDGER_ERROR"

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        if code:
            self.code = code


def assert_balanced(entries: list[tuple[uuid.UUID, str, Decimal]]) -> None:
    if any(
        t not in ("DEBIT", "CREDIT")
        or not a.is_finite()
        or a <= 0
        or a >= 10**16
        or a != a.quantize(Decimal(".01"))
        for _, t, a in entries
    ):
        raise LedgerError("invalid entry", "UNBALANCED")
    debit = sum((a for _, t, a in entries if t == "DEBIT"), Decimal("0"))
    credit = sum((a for _, t, a in entries if t == "CREDIT"), Decimal("0"))
    if debit != credit or debit <= 0:
        raise LedgerError(f"unbalanced transaction: debit={debit} credit={credit}", "UNBALANCED")
