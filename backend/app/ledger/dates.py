"""Book dates. An entry belongs to the India date it was posted on (its created_at, in the group's
time zone). Periods and statements are cut on those dates; the financial year runs April to March.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from ..core.time import INDIA_TZ, zone

FY_START_MONTH = 4


def day_start(day: date, tz: str = INDIA_TZ) -> datetime:
    """The first moment of this date where the group is, as an aware datetime."""
    return datetime.combine(day, time.min, tzinfo=zone(tz))


def after(day: date, tz: str = INDIA_TZ) -> datetime:
    """The first moment after this date: entries before it are on or before the date."""
    return day_start(day + timedelta(days=1), tz)


def entry_day(created_at: datetime, tz: str = INDIA_TZ) -> date:
    return created_at.astimezone(zone(tz)).date()


def financial_year_start(day: date) -> date:
    return date(day.year if day.month >= FY_START_MONTH else day.year - 1, FY_START_MONTH, 1)


def financial_year_end(start: date) -> date:
    return date(start.year + 1, FY_START_MONTH, 1) - timedelta(days=1)


def month_end(start: date) -> date:
    following = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return following - timedelta(days=1)
