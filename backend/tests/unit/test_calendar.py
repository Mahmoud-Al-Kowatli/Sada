import datetime as dt

from app.shared.domain.calendar import business_window


def test_calendar_boundaries():
    start, end = business_window(dt.date(2026, 3, 8), "America/New_York")
    assert end - start == dt.timedelta(hours=23)
    assert business_window(dt.date(2026, 1, 1), "Asia/Riyadh")[0] == dt.datetime(
        2025, 12, 31, 21, tzinfo=dt.UTC
    )
