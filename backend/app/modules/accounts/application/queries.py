import datetime as dt

from app.core.config import get_settings
from app.shared.domain.calendar import business_window
from app.shared.domain.exceptions import DomainError


def date_bounds(start: dt.date | None, end: dt.date | None) -> tuple[dt.datetime | None, dt.datetime | None]:
    zone = get_settings().business_timezone
    if (start and end and start > end) or (start and start.year < 2) or (end and end.year >= 9999):
        raise DomainError("INVALID_PERIOD", "فترة غير صالحة")
    return (
        business_window(start, zone)[0] if start else None,
        business_window(end, zone)[1] if end else None,
    )
