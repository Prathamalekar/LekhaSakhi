"""Her income and cost diary, and her progress to the Lakhpati Didi mark.

`log_income` drafts an entry from her words; it counts only after her "haan" (`answer_entry`).
`lakhpati_progress` estimates a year's household income from the months she recorded: the mark is
₹1 lakh a year or more across at least four seasons (planner/rules.yaml), and it is always said as an
estimate from her own diary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.phrases import Line, say
from ..core.time import now
from ..planner.readiness import rules
from .models import ACTIVITY_KINDS, DRAFT, DROPPED, IN, KEPT, OUT, Activity, IncomeEntry

MAX_ENTRY = 1_000_000           # ₹10 lakh in one entry: anything above is a mishearing
MAX_NOTE = 120


def add_activity(session: Session, *, group_id: str, member_id: str, kind: str, name: str,
                 started_on: date | None, created_by: str) -> Activity:
    """`add_activity`: what she does for income."""
    if kind not in ACTIVITY_KINDS:
        fail("bad_activity", "activity_kind_unknown", 422)
    row = Activity(group_id=group_id, member_id=member_id, kind=kind, name=" ".join((name or "").split())[:MAX_NOTE],
                   started_on=started_on, created_by=created_by)
    session.add(row)
    session.flush()
    audit(session, "activity_added", created_by, row.id, {"kind": kind})
    return row


def activities_of(session: Session, group_id: str, member_id: str) -> list[Activity]:
    return list(session.exec(select(Activity).where(Activity.group_id == group_id, Activity.member_id == member_id,
                                                    Activity.status == "active")
                             .order_by(Activity.created_at, Activity.id)).all())


def log_income(session: Session, *, group_id: str, member_id: str, direction: str, amount: int, day_of: date,
               activity_id: str | None, note: str, utterance: str, created_by: str, day: date) -> IncomeEntry:
    """`log_income`: a draft entry from her words, read back before it counts."""
    if direction not in (IN, OUT):
        fail("bad_direction", "income_direction_bad", 422)
    try:
        rupees(amount, "entry amount", MAX_ENTRY)
    except (TypeError, ValueError):
        fail("bad_amount", "income_amount_bad", 422)
    if amount <= 0:
        fail("bad_amount", "income_amount_bad", 422)
    if day_of > day or day_of < day - timedelta(days=366):
        fail("bad_date", "income_date_bad", 422)
    if activity_id is not None:
        activity = session.get(Activity, activity_id)
        if activity is None or activity.member_id != member_id:
            fail("unknown_activity", "activity_unknown", 404)
    row = IncomeEntry(group_id=group_id, member_id=member_id, activity_id=activity_id, direction=direction,
                      amount=amount, day=day_of, note=" ".join((note or "").split())[:MAX_NOTE],
                      utterance=(utterance or "")[:500], created_by=created_by)
    session.add(row)
    session.flush()
    audit(session, "income_drafted", created_by, row.id, {"direction": direction})
    return row


def get_entry(session: Session, entry_id: str) -> IncomeEntry:
    row = session.get(IncomeEntry, entry_id)
    if row is None:
        raise api_error("unknown_entry", "income_unknown", 404)
    return row


def answer_entry(session: Session, row: IncomeEntry, decision: str | None, person_id: str) -> str:
    """Her reply to the read-back: kept | dropped | unclear | already."""
    if row.status != DRAFT:
        return "already"
    if decision not in ("yes", "no"):
        return "unclear"
    row.status = KEPT if decision == "yes" else DROPPED
    row.confirmed_at = now() if decision == "yes" else None
    session.add(row)
    audit(session, f"income_{row.status}", person_id, row.id, {})
    return row.status


def read_back(row: IncomeEntry) -> Line:
    note = Line(row.note, row.note) if row.note else say("income_no_note")
    return say("income_readback_in" if row.direction == IN else "income_readback_out", amount=row.amount, note=note)


def entries_of(session: Session, group_id: str, member_id: str, start: date, end: date) -> list[IncomeEntry]:
    return list(session.exec(select(IncomeEntry).where(
        IncomeEntry.group_id == group_id, IncomeEntry.member_id == member_id, IncomeEntry.status == KEPT,
        IncomeEntry.day >= start, IncomeEntry.day <= end).order_by(IncomeEntry.day, IncomeEntry.id)).all())


@dataclass(frozen=True)
class Summary:
    start: date
    end: date
    income: int
    costs: int
    by_activity: dict[str, dict[str, int]]     # activity id ("" for none) -> {income, costs, net}

    @property
    def net(self) -> int:
        return self.income - self.costs

    def facts(self) -> dict[str, Any]:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(), "income": self.income,
                "costs": self.costs, "net": self.net, "by_activity": self.by_activity}


def income_summary(session: Session, group_id: str, member_id: str, start: date, end: date) -> Summary:
    """`income_summary`: income, costs and net by activity, over the period."""
    rows = entries_of(session, group_id, member_id, start, end)
    by: dict[str, dict[str, int]] = {}
    for r in rows:
        slot = by.setdefault(r.activity_id or "", {"income": 0, "costs": 0, "net": 0})
        slot["income" if r.direction == IN else "costs"] += r.amount
        slot["net"] = slot["income"] - slot["costs"]
    return Summary(start, end, sum(r.amount for r in rows if r.direction == IN),
                   sum(r.amount for r in rows if r.direction == OUT), by)


def monthly_net(session: Session, group_id: str, member_id: str, day: date) -> tuple[int, int]:
    """Her average monthly net income over the last year, from the months she recorded, rounded
    down (never overstated); and how many months that is. For a loan's appraisal, with her consent."""
    rows = entries_of(session, group_id, member_id, day - timedelta(days=365), day)
    months = len({(r.day.year, r.day.month) for r in rows})
    net = sum(r.amount if r.direction == IN else -r.amount for r in rows)
    return (net // months if months else 0), months


def _season(day: date) -> tuple[int, int]:
    return day.year, (day.month - 1) // 3


@dataclass(frozen=True)
class Lakhpati:
    yearly_estimate: int
    mark: int
    gap: int
    months_recorded: int
    seasons_recorded: int
    seasons_needed: int

    @property
    def reached(self) -> bool:
        return self.gap == 0 and self.seasons_recorded >= self.seasons_needed

    def facts(self) -> dict[str, Any]:
        return {"yearly_estimate": self.yearly_estimate, "mark": self.mark, "gap": self.gap,
                "months_recorded": self.months_recorded, "seasons_recorded": self.seasons_recorded,
                "seasons_needed": self.seasons_needed, "reached": self.reached, "estimate": True}


def lakhpati_progress(session: Session, group_id: str, member_id: str, day: date) -> Lakhpati:
    """`lakhpati_progress`: the last year's net income from her diary, scaled to twelve months when
    she recorded fewer, against the Lakhpati Didi mark. Rounded down: never overstated."""
    rule = rules()["lakhpati"]
    rows = entries_of(session, group_id, member_id, day - timedelta(days=365), day)
    months = {(r.day.year, r.day.month) for r in rows}
    seasons = {_season(r.day) for r in rows}
    net = sum(r.amount if r.direction == IN else -r.amount for r in rows)
    estimate = max(0, net * 12 // len(months)) if months else 0
    return Lakhpati(estimate, rule["yearly_income"], max(0, rule["yearly_income"] - estimate), len(months),
                    len(seasons), rule["seasons"])
