import datetime as dt
from zoneinfo import ZoneInfo


def business_window(day: dt.date, zone: str) -> tuple[dt.datetime, dt.datetime]:
    """Half-open interval in UTC, including 23/25 hour days."""
    local = dt.datetime.combine(day, dt.time.min, tzinfo=ZoneInfo(zone))
    return local.astimezone(dt.UTC), (local + dt.timedelta(days=1)).astimezone(dt.UTC)


def today(zone: str) -> tuple[dt.datetime, dt.datetime]:
    return business_window(dt.datetime.now(ZoneInfo(zone)).date(), zone)
