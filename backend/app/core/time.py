"""The time. Every stored time is timezone-aware UTC; meeting dates are India dates."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

INDIA_TZ = "Asia/Kolkata"
_INDIA_FIXED = timezone(timedelta(hours=5, minutes=30))


def zone(name: str = INDIA_TZ) -> tzinfo:
    """The named time zone, or India time if the name is broken or the zone database is missing."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return _INDIA_FIXED


def now() -> datetime:
    """The current moment, timezone-aware (UTC)."""
    return datetime.now(timezone.utc)


def today(tz_name: str = INDIA_TZ) -> date:
    """Today's date where the group meets (India by default, from the TZ setting)."""
    return datetime.now(zone(tz_name)).date()
