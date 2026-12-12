"""Her savings goals: drafted from her words, read back, and kept only after her "haan".

A goal moves no money. Its progress is her voluntary savings in the books, shared across her active
goals oldest first, so the numbers always agree with her khata. Changing a goal makes a new version
(the old one is kept, marked "replaced"); closing one marks it done or cancelled.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.phrases import Line, say
from ..core.time import now
from ..ledger.accounts import VOLUNTARY
from ..ledger.positions import position_of
from ..meetings.schedule import count_planned
from ..registry.bylaws import bylaws_on
from ..voice.readback import date_line
from .models import ACTIVE, CANCELLED, DONE, DRAFT, GOAL_KINDS, REPLACED, Goal
from .schemes import per_period

MAX_GOAL = 10_000_000            # ₹1 crore: anything above is a mishearing
MAX_YEARS = 25
MAX_TITLE = 80
ON_TRACK, BEHIND, REACHED = "on_track", "behind", "reached"


def _title(title: str, kind: str) -> str:
    text = " ".join((title or "").split())[:MAX_TITLE]
    return text or kind


def _check(kind: str, amount: int, target_date: date, day: date) -> None:
    if kind not in GOAL_KINDS:
        fail("bad_goal_kind", "goal_kind_unknown", 422)
    try:
        rupees(amount, "goal amount", MAX_GOAL)
    except (TypeError, ValueError):
        fail("bad_amount", "goal_amount_bad", 422)
    if amount <= 0:
        fail("bad_amount", "goal_amount_bad", 422)
    if not day < target_date <= day + timedelta(days=366 * MAX_YEARS):
        fail("bad_goal_date", "goal_date_bad", 422)


def draft_goal(session: Session, *, group_id: str, member_id: str, kind: str, amount: int, target_date: date,
               title: str, utterance: str, created_by: str, day: date) -> Goal:
    """`create_goal`: a draft from her words. Nothing is kept until she says "haan" (`answer_goal`)."""
    _check(kind, amount, target_date, day)
    goal = Goal(group_id=group_id, member_id=member_id, kind=kind, title=_title(title, kind), amount=amount,
                target_date=target_date, utterance=(utterance or "")[:500], created_by=created_by)
    session.add(goal)
    session.flush()
    audit(session, "goal_drafted", created_by, goal.id, {"kind": kind})
    return goal


def change_goal(session: Session, goal: Goal, *, amount: int | None, target_date: date | None, utterance: str,
                created_by: str, day: date) -> Goal:
    """`change_goal`: a new version as a draft; the old one stands until she says "haan"."""
    if goal.status != ACTIVE:
        fail("goal_not_active", "goal_not_active", 409)
    new_amount = goal.amount if amount is None else amount
    new_date = goal.target_date if target_date is None else target_date
    _check(goal.kind, new_amount, new_date, day)
    new = Goal(group_id=goal.group_id, member_id=goal.member_id, kind=goal.kind, title=goal.title, amount=new_amount,
               target_date=new_date, utterance=(utterance or "")[:500], version=goal.version + 1, replaces=goal.id,
               created_by=created_by)
    session.add(new)
    session.flush()
    audit(session, "goal_change_drafted", created_by, new.id, {"replaces": goal.id})
    return new


def answer_goal(session: Session, goal: Goal, decision: str | None, person_id: str) -> str:
    """Her reply to the read-back: "yes" keeps it (a change replaces the old version), "no" drops it.
    Returns kept | dropped | unclear | already."""
    if goal.status != DRAFT:
        return "already"
    if decision == "yes":
        if goal.replaces:
            old = session.get(Goal, goal.replaces)
            if old is None or old.status != ACTIVE:
                goal.status = CANCELLED
                session.add(goal)
                return "already"
            old.status = REPLACED
            session.add(old)
        goal.status, goal.confirmed_at = ACTIVE, now()
        session.add(goal)
        audit(session, "goal_kept", person_id, goal.id, {"version": goal.version})
        return "kept"
    if decision == "no":
        goal.status = CANCELLED
        session.add(goal)
        audit(session, "goal_dropped", person_id, goal.id, {})
        return "dropped"
    return "unclear"


def close_goal(session: Session, goal: Goal, *, reached: bool, person_id: str) -> Goal:
    """`close_goal`: done (she reached it) or cancelled (she stopped). History stays."""
    if goal.status != ACTIVE:
        fail("goal_not_active", "goal_not_active", 409)
    goal.status = DONE if reached else CANCELLED
    session.add(goal)
    audit(session, "goal_closed", person_id, goal.id, {"status": goal.status})
    return goal


def goals_of(session: Session, group_id: str, member_id: str, *, with_closed: bool = False) -> list[Goal]:
    statuses = (ACTIVE, DONE, CANCELLED) if with_closed else (ACTIVE,)
    return list(session.exec(select(Goal).where(Goal.group_id == group_id, Goal.member_id == member_id,
                                                Goal.status.in_(statuses))
                             .order_by(Goal.created_at, Goal.id)).all())


def get_goal(session: Session, goal_id: str) -> Goal:
    goal = session.get(Goal, goal_id)
    if goal is None:
        raise api_error("unknown_goal", "goal_unknown", 404)
    return goal


@dataclass(frozen=True)
class Plan:
    meetings_left: int
    per_meeting: int                 # without the group's savings interest
    per_meeting_with_interest: int   # with it (equal to per_meeting when the group pays none)
    still_needed: int


def _with_interest(need: int, meetings: int, per_month: int, percent_per_year: int) -> int:
    """Equal amounts each meeting that, with simple interest on each from its meeting to the target,
    add up to the need. Rounded up."""
    if meetings <= 0 or percent_per_year <= 0:
        return per_period(need, meetings)
    rate = Fraction(percent_per_year, 100)
    factor = sum(1 + rate * Fraction(meetings - 1 - i, per_month * 12) for i in range(meetings))
    return int(-(-Fraction(need) // factor))


def goal_plan(session: Session, goal: Goal, day: date, saved: int = 0) -> Plan:
    """`goal_plan`: how much to put in at each meeting from now to the target, rounded up."""
    need = max(0, goal.amount - saved)
    rules = bylaws_on(session, goal.group_id, day).rules
    meetings = count_planned(session, goal.group_id, day, goal.target_date)
    if meetings is None:                              # no bylaws: assume one meeting a month
        meetings = max(1, (goal.target_date.year - day.year) * 12 + goal.target_date.month - day.month)
    plain = per_period(need, meetings)
    return Plan(meetings, plain, min(plain, _with_interest(need, meetings, rules.meetings_per_month,
                                                           rules.savings_interest_percent_per_year)), need)


@dataclass(frozen=True)
class Progress:
    goal: Goal
    saved: int
    still_needed: int
    expected_by_now: int
    status: str                      # on_track | behind | reached
    plan: Plan

    def facts(self) -> dict[str, Any]:
        g = self.goal
        return {"goal_id": g.id, "kind": g.kind, "title": g.title, "amount": g.amount,
                "target_date": g.target_date.isoformat(), "saved": self.saved, "still_needed": self.still_needed,
                "status": self.status, "meetings_left": self.plan.meetings_left, "per_meeting": self.plan.per_meeting,
                "per_meeting_with_interest": self.plan.per_meeting_with_interest}


def _expected(goal: Goal, day: date) -> int:
    start = (goal.confirmed_at.date() if goal.confirmed_at else goal.created_at.date())
    span = (goal.target_date - start).days
    if span <= 0:
        return goal.amount
    gone = min(max((day - start).days, 0), span)
    return goal.amount * gone // span


def goal_progress(session: Session, group_id: str, member_id: str, day: date) -> list[Progress]:
    """`goal_progress`: her voluntary savings shared across her active goals, oldest first."""
    left = position_of(session, group_id, member_id).savings.get(VOLUNTARY, 0)
    out = []
    for goal in goals_of(session, group_id, member_id):
        saved = min(left, goal.amount)
        left -= saved
        expected = _expected(goal, day)
        status = REACHED if saved >= goal.amount else ON_TRACK if saved >= expected else BEHIND
        out.append(Progress(goal, saved, goal.amount - saved, expected, status, goal_plan(session, goal, day, saved)))
    return out


def read_back(session: Session, goal: Goal, day: date) -> Line:
    """What she hears before her "haan": the goal, the date and the amount at each meeting."""
    plan = goal_plan(session, goal, day)
    return say("goal_readback", title=Line(goal.title, goal.title), amount=goal.amount,
               date=date_line(goal.target_date, year=True), per_meeting=plan.per_meeting)


def progress_line(p: Progress) -> Line:
    if p.status == REACHED:
        return say("goal_reached", title=Line(p.goal.title, p.goal.title), amount=p.goal.amount)
    key = "goal_on_track" if p.status == ON_TRACK else "goal_behind"
    return say(key, title=Line(p.goal.title, p.goal.title), saved=p.saved, left=p.still_needed,
               per_meeting=p.plan.per_meeting)
