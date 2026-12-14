"""Time helpers. Calendar rules are evaluated in Africa/Johannesburg (6.1)."""
from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")

_override: datetime | None = None


def utcnow() -> datetime:
    return _override if _override is not None else datetime.now(UTC)


def today() -> date:
    """Today's calendar date in South Africa."""
    return utcnow().astimezone(SAST).date()


def set_clock(value: datetime | None) -> None:
    """Freeze the clock (tests and the demo seed only)."""
    global _override
    _override = value


# South African public holidays with fixed dates (Public Holidays Act 36 of 1994).
# Easter-based holidays are computed. Sunday holidays move to Monday.
_FIXED = [(1, 1), (3, 21), (4, 27), (5, 1), (6, 16), (8, 9), (9, 24), (12, 16), (12, 25), (12, 26)]


def _easter(year: int) -> date:
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def public_holidays(year: int) -> set[date]:
    days = {date(year, m, d) for m, d in _FIXED}
    days |= {d + timedelta(days=1) for d in list(days) if d.weekday() == 6}
    easter = _easter(year)
    days |= {easter - timedelta(days=2), easter + timedelta(days=1)}  # Good Friday, Family Day
    return days


def is_public_holiday(d: date) -> bool:
    return d in public_holidays(d.year)


def is_working_day(d: date) -> bool:
    return d.weekday() < 5 and not is_public_holiday(d)


def add_working_days(start: datetime, days: int) -> datetime:
    local = start.astimezone(SAST)
    d = local.date()
    added = 0
    while added < days:
        d += timedelta(days=1)
        if is_working_day(d):
            added += 1
    # The window closes at the end of that SAST working day.
    return datetime.combine(d, time(23, 59, 59), SAST).astimezone(UTC)


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())
