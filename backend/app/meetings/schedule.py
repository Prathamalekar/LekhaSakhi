"""The meeting calendar, filled from the bylaws (`plan_meetings`).

Each bylaws version plans its own stretch of dates: weekly and fortnightly meetings fall on the
bylaws' weekday, monthly ones on its day of the month. With no fixed day the group's first
meeting sets it (or else the date its rules began). Fortnightly meetings keep the same rhythm
from that first date, so asking for any range gives the same dates. Nothing is stored: the
calendar is always worked out again from the bylaws and the meetings actually held.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.errors import fail
from ..registry.bylaws import WEEKDAYS, BylawsVersion, Rules, history
from .models import Meeting
from .states import REGULAR

MAX_DAYS = 366
HELD, EXTRA, MISSED, DUE, UPCOMING = "held", "extra", "missed", "due", "upcoming"


@dataclass(frozen=True)
class PlannedMeeting:
    day: date
    status: str                   # held | extra (held off the plan) | missed | due (today) | upcoming
    meeting_id: str | None = None
    number: int | None = None


def _anchor(session: Session, group_id: str, versions: list[BylawsVersion]) -> date:
    first = session.exec(select(Meeting.date).where(Meeting.group_id == group_id, Meeting.type == REGULAR)
                         .order_by(Meeting.date)).first()
    return first or versions[0].effective_from


def _monthly(rules: Rules, anchor: date, lo: date, hi: date) -> Iterator[date]:
    day = int(rules.meeting_day) if rules.meeting_day else min(anchor.day, 28)
    year, month = lo.year, lo.month
    while date(year, month, 1) <= hi:
        candidate = date(year, month, day)
        if lo <= candidate <= hi:
            yield candidate
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _every(rules: Rules, anchor: date, lo: date, hi: date, step: int) -> Iterator[date]:
    weekday = WEEKDAYS.index(rules.meeting_day) if rules.meeting_day else anchor.weekday()
    base = anchor + timedelta(days=(weekday - anchor.weekday()) % 7)   # the rhythm's first meeting
    steps = -((base - lo).days // step)                                 # ceil((lo - base) / step)
    current = base + timedelta(days=steps * step)
    while current <= hi:
        if current >= lo:
            yield current
        current += timedelta(days=step)


def _dates(rules: Rules, anchor: date, lo: date, hi: date) -> Iterator[date]:
    if rules.meeting_frequency == "monthly":
        return _monthly(rules, anchor, lo, hi)
    return _every(rules, anchor, lo, hi, 7 if rules.meeting_frequency == "weekly" else 14)


def planned_dates(versions: list[BylawsVersion], anchor: date, start: date, end: date) -> list[date]:
    """The dates the bylaws plan between start and end. Version 1 also covers dates before it
    began (the founding rules, as registry.bylaws_on reads them)."""
    out: list[date] = []
    for i, version in enumerate(versions):
        lo = start if i == 0 else max(start, version.effective_from)
        hi = end if i + 1 == len(versions) else min(end, versions[i + 1].effective_from - timedelta(days=1))
        if lo <= hi:
            out.extend(_dates(version.rules, anchor, lo, hi))
    return out


def plan_meetings(session: Session, group_id: str, start: date, end: date, *, today: date) -> list[PlannedMeeting]:
    """Fill the calendar from start to end: planned dates, and the meetings held, in date order."""
    if end < start or (end - start).days > MAX_DAYS:
        fail("plan_range", "meeting_plan_range", 422)
    versions = history(session, group_id)
    if not versions:
        fail("no_bylaws", "bylaws_none", 409)
    planned = planned_dates(versions, _anchor(session, group_id, versions), start, end)
    held = {m.date: m for m in session.exec(
        select(Meeting).where(Meeting.group_id == group_id, Meeting.type == REGULAR, Meeting.date >= start,
                              Meeting.date <= end).order_by(Meeting.number)).all()}
    out = []
    for day in planned:
        meeting = held.pop(day, None)
        if meeting is not None:
            out.append(PlannedMeeting(day, HELD, meeting.id, meeting.number))
        else:
            out.append(PlannedMeeting(day, MISSED if day < today else DUE if day == today else UPCOMING))
    out.extend(PlannedMeeting(m.date, EXTRA, m.id, m.number) for m in held.values())
    return sorted(out, key=lambda p: (p.day, p.number or 0))


def next_planned(session: Session, group_id: str, after: date) -> date | None:
    """The first planned date after this one, within a year."""
    versions = history(session, group_id)
    if not versions:
        return None
    dates = planned_dates(versions, _anchor(session, group_id, versions), after + timedelta(days=1),
                          after + timedelta(days=MAX_DAYS))
    return dates[0] if dates else None


def count_planned(session: Session, group_id: str, after: date, until: date) -> int | None:
    """How many meetings the bylaws plan after one day up to and including another (any span: a
    goal may be years away). None when the group has no bylaws yet."""
    versions = history(session, group_id)
    if not versions:
        return None
    if until <= after:
        return 0
    return len(planned_dates(versions, _anchor(session, group_id, versions), after + timedelta(days=1), until))
