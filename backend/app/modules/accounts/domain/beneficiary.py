import re
from uuid import UUID

from app.shared.domain.exceptions import DomainError


def digits(value: str) -> str:
    return value.strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))


def normalized(value: str) -> str:
    number = digits(value)
    if not re.fullmatch("[0-9]{6,34}", number):
        raise DomainError("INVALID_ACCOUNT", "رقم الحساب غير صالح")
    return number


def check_destination(owner: UUID, customer: UUID | None, status: str | None) -> None:
    if not customer or owner == customer or status != "ACTIVE":
        raise DomainError("DESTINATION_NOT_FOUND", "حساب المستفيد غير متاح")
