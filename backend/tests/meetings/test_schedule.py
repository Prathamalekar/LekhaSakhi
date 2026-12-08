"""plan_meetings: the calendar from the bylaws. Pure date maths, no database."""

from datetime import date

from app.meetings.schedule import planned_dates
from app.registry.bylaws import BylawsVersion, Rules


def version(n: int, start: date, **rules) -> BylawsVersion:
    return BylawsVersion("g", n, start, Rules(**rules), "resolution")


def test_weekly_on_the_bylaws_weekday():
    v = [version(1, date(2026, 1, 1), meeting_frequency="weekly", meeting_day="tuesday")]
    days = planned_dates(v, date(2026, 1, 1), date(2026, 12, 1), date(2026, 12, 31))
    assert days == [date(2026, 12, d) for d in (1, 8, 15, 22, 29)]
    assert all(d.weekday() == 1 for d in days)


def test_monthly_on_the_day_and_without_one_on_the_first_meetings_day():
    fixed = [version(1, date(2026, 1, 1), meeting_day="10")]
    assert planned_dates(fixed, date(2026, 1, 1), date(2026, 10, 1), date(2026, 12, 31)) == [
        date(2026, 10, 10), date(2026, 11, 10), date(2026, 12, 10)]
    free = [version(1, date(2026, 1, 1))]
    assert planned_dates(free, date(2026, 3, 31), date(2026, 11, 1), date(2027, 1, 31)) == [
        date(2026, 11, 28), date(2026, 12, 28), date(2027, 1, 28)]          # day 31 is kept to 28


def test_fortnightly_keeps_its_rhythm_whatever_range_is_asked():
    v = [version(1, date(2026, 1, 1), meeting_frequency="fortnightly", meeting_day="friday")]
    anchor = date(2026, 1, 2)                                               # the first meeting, a Friday
    whole = planned_dates(v, anchor, date(2026, 11, 1), date(2026, 12, 31))
    later = planned_dates(v, anchor, date(2026, 12, 1), date(2026, 12, 31))
    assert [d for d in whole if d.month == 12] == later
    assert all((d - anchor).days % 14 == 0 for d in whole)


def test_a_new_bylaws_version_plans_from_its_own_date():
    v = [version(1, date(2026, 1, 1), meeting_day="5"),
         version(2, date(2026, 11, 15), meeting_frequency="weekly", meeting_day="monday")]
    days = planned_dates(v, date(2026, 1, 5), date(2026, 10, 1), date(2026, 11, 30))
    assert days == [date(2026, 10, 5), date(2026, 11, 5), date(2026, 11, 16), date(2026, 11, 23),
                    date(2026, 11, 30)]
