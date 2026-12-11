"""`vo_dashboard` and `clf_dashboard`: how each group under a VO or CLF is doing, in totals only.

Every figure comes from the SHG's own books and meetings, read through the federation's session
(federation.scope). Nothing here names a member or says her balance: counts and group totals
only, as the spec's rule says ("member details only where the SHG agreed": no SHG has a way to
agree yet, so none are shown). A dispute she sent to the VO herself is counted here and read in
federation.disputes. Each SHG also has its bank grading estimate (reports.scorecard) and its CIF
instalments late (federation.cif `cif_dues`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.phrases import Line, count_line, say
from ..ledger.positions import group_totals
from ..ledger.seals import last_seal
from ..loans.repayment import loans_of, member_overdue
from ..models import Group, Meeting
from ..planner.readiness import panchasutra
from ..registry.members import members_of
from ..reports.scorecard import grading_scorecard
from ..trust.anomaly import flags_of
from ..trust.models import OPEN, Dispute
from .cif import cif_dues, outstanding
from .models import ACTIVE, CifLoan

NO_MEETING_DAYS = 35        # no meeting for this long: the group may have stopped meeting
UNSEALED_DAYS = 7           # a meeting closed this long ago and not sealed
LONG_OVERDUE_DAYS = 90      # a member's loan this late (NPA in the bank's terms)


@dataclass
class Alert:
    rule: str                   # no_meeting | cash_gap | unsealed | overdue | flags | cif_overdue | disputes
    group_id: str
    group_name: str
    value: int                  # days, rupees or a count, as the rule says
    next_step: str              # a phrase key the screen says: what the VO should do


@dataclass
class GroupHealth:
    group_id: str
    name: str
    kind: str
    status: str
    members: int
    savings: int
    loans_out: int
    cash: int
    last_meeting_on: date | None
    days_since_meeting: int | None
    meetings_held: int
    last_seal_on: date | None
    unsealed_meetings: int
    cash_gap: int | None        # counted less expected at the last meeting with a count (+ more, - less)
    borrowers: int
    late_borrowers: int
    overdue: int                # rupees due and not paid, all members together
    long_overdue_borrowers: int
    open_flags: int
    panchasutra_ok: int         # how many of the five habits hold (an unknown one does not count)
    panchasutra_known: int
    cif_outstanding: int
    cif_late: int = 0               # CIF instalments due and not paid, rupees
    cif_days_late: int = 0
    disputes_waiting: int = 0       # sent to the VO, open, and not yet advised
    grade: str | None = None        # the bank grading estimate (A, B, C); none for a VO's row in a CLF
    grade_points: int | None = None
    alerts: list[Alert] = field(default_factory=list)


def _meetings(session: Session, group_id: str) -> list[Meeting]:
    return list(session.exec(select(Meeting).where(Meeting.group_id == group_id, Meeting.type == "regular")
                             .order_by(Meeting.date.desc(), Meeting.number.desc())).all())  # type: ignore[attr-defined]


def _cif_outstanding(session: Session, vo_id: str | None, shg_id: str) -> int:
    if vo_id is None:
        return 0
    rows = session.exec(select(CifLoan).where(CifLoan.group_id == vo_id, CifLoan.shg_id == shg_id,
                                              CifLoan.status == ACTIVE)).all()
    return outstanding(session, vo_id, shg_id) if rows else 0


def _cif_late(session: Session, vo_id: str | None, shg_id: str, day: date) -> tuple[int, int]:
    if vo_id is None:
        return 0, 0
    rows = session.exec(select(CifLoan).where(CifLoan.group_id == vo_id, CifLoan.shg_id == shg_id,
                                              CifLoan.status == ACTIVE)).all()
    dues = [d for r in rows if (d := cif_dues(session, r, day)) is not None]
    return sum(d.late for d in dues), max((d.days_late for d in dues), default=0)


def _disputes_waiting(session: Session, vo_id: str | None, shg_id: str) -> int:
    if vo_id is None:
        return 0
    rows = session.exec(select(Dispute).where(Dispute.group_id == shg_id, Dispute.escalated_to == vo_id,
                                              Dispute.status == OPEN, Dispute.vo_advice == "")).all()
    return len(rows)


def shg_health(session: Session, shg: Group, day: date) -> GroupHealth:
    """One SHG's health on `day`, with the alerts its figures raise (`raise_alert`)."""
    meetings = _meetings(session, shg.id)
    held = [m for m in meetings if m.status in ("closed", "sealed")]
    last = held[0] if held else None
    counted = next((m for m in held if m.counted_cash is not None and m.expected_cash is not None), None)
    seal = last_seal(session, shg.id)
    unsealed = [m for m in held if m.status == "closed"]
    totals = group_totals(session, shg.id)
    borrowers = {loan.member_id for loan in loans_of(session, shg.id)}
    late = [member_overdue(session, shg.id, m, day) for m in sorted(borrowers)]
    late = [o for o in late if o.days_late > 0]
    checks = panchasutra(session, shg, day)
    health = GroupHealth(
        group_id=shg.id, name=shg.name, kind=shg.kind, status=shg.status,
        members=sum(1 for m in members_of(session, shg.id) if m.left_on is None),
        savings=totals.savings, loans_out=totals.loans_out, cash=totals.cash,
        last_meeting_on=last.date if last else None,
        days_since_meeting=(day - last.date).days if last else None, meetings_held=len(held),
        last_seal_on=seal.created_at.date() if seal else None, unsealed_meetings=len(unsealed),
        cash_gap=(counted.counted_cash - counted.expected_cash) if counted else None,  # type: ignore[operator]
        borrowers=len(borrowers), late_borrowers=len(late), overdue=sum(o.amount for o in late),
        long_overdue_borrowers=sum(1 for o in late if o.days_late > LONG_OVERDUE_DAYS),
        open_flags=len(flags_of(session, shg.id)),
        panchasutra_ok=sum(1 for c in checks if c.ok), panchasutra_known=sum(1 for c in checks if c.ok is not None),
        cif_outstanding=_cif_outstanding(session, shg.parent_id, shg.id))
    health.cif_late, health.cif_days_late = _cif_late(session, shg.parent_id, shg.id, day)
    health.disputes_waiting = _disputes_waiting(session, shg.parent_id, shg.id)
    card = grading_scorecard(session, shg, day)
    health.grade, health.grade_points = card.grade, card.points
    health.alerts = raise_alerts(health, unsealed, day)
    return health


def raise_alerts(h: GroupHealth, unsealed: list[Meeting], day: date) -> list[Alert]:
    """`raise_alert`: the rules a VO is told about, each with a next step."""
    found: list[Alert] = []

    def add(rule: str, value: int, step: str) -> None:
        found.append(Alert(rule, h.group_id, h.name, value, step))

    if h.status == "active" and (h.days_since_meeting is None or h.days_since_meeting > NO_MEETING_DAYS):
        add("no_meeting", h.days_since_meeting or 0, "fed_step_visit")
    if h.cash_gap:
        add("cash_gap", h.cash_gap, "fed_step_cash")
    waiting = [m for m in unsealed if m.closed_at and day - m.closed_at.date() > timedelta(days=UNSEALED_DAYS)]
    if waiting:
        add("unsealed", len(waiting), "fed_step_seal")
    if h.long_overdue_borrowers:
        add("overdue", h.long_overdue_borrowers, "fed_step_overdue")
    if h.open_flags:
        add("flags", h.open_flags, "fed_step_flags")
    if h.cif_days_late:
        add("cif_overdue", h.cif_days_late, "fed_step_cif")
    if h.disputes_waiting:
        add("disputes", h.disputes_waiting, "fed_step_disputes")
    return found


def alert_line(a: Alert) -> Line:
    """The alert in words, then what to do about it."""
    shg = Line(a.group_name, a.group_name)
    if a.rule == "no_meeting" and not a.value:
        what = say("fed_alert_no_meeting_never", shg=shg)
    elif a.rule == "cash_gap":
        what = say("fed_alert_cash_gap", shg=shg, value=abs(a.value))
    else:
        what = say(f"fed_alert_{a.rule}", shg=shg, value=count_line(a.value))
    step = say(a.next_step)
    return Line(f"{what.speak} {step.speak}", f"{what.show} {step.show}")


def summary_line(d: "Dashboard") -> Line:
    t = d.totals
    return say("fed_summary", groups=count_line(t["groups"]), savings=t["savings"], loans=t["loans_out"],
               alerts=count_line(t["alerts"]))


@dataclass
class Dashboard:
    group_id: str
    name: str
    kind: str                   # vo | clf
    groups: list[GroupHealth]   # a VO: its SHGs; a CLF: its VOs, each a sum of its SHGs
    totals: dict[str, int]
    alerts: list[Alert]

    def facts(self) -> dict[str, Any]:
        return asdict(self)


SUMMED = ("members", "savings", "loans_out", "cash", "overdue", "late_borrowers", "borrowers",
          "unsealed_meetings", "open_flags", "cif_outstanding", "cif_late", "disputes_waiting")


def _totals(rows: list[GroupHealth]) -> dict[str, int]:
    totals = {name: sum(getattr(r, name) for r in rows) for name in SUMMED}
    totals["groups"] = len(rows)
    totals["alerts"] = sum(len(r.alerts) for r in rows)
    return totals


def vo_dashboard(session: Session, vo: Group, day: date) -> Dashboard:
    """`vo_dashboard`: per SHG, its last meeting and seal, cash gap, overdue, Panchasutra score and alerts."""
    shgs = list(session.exec(select(Group).where(Group.parent_id == vo.id, Group.kind == "shg")
                             .order_by(Group.name, Group.id)).all())
    rows = [shg_health(session, shg, day) for shg in shgs]
    return Dashboard(vo.id, vo.name, vo.kind, rows, _totals(rows), [a for r in rows for a in r.alerts])


def clf_dashboard(session: Session, clf: Group, day: date) -> Dashboard:
    """`clf_dashboard`: the same one level up: each VO as the sum of its SHGs. Totals only."""
    rows: list[GroupHealth] = []
    alerts: list[Alert] = []
    for vo in session.exec(select(Group).where(Group.parent_id == clf.id, Group.kind == "vo")
                           .order_by(Group.name, Group.id)).all():
        inner = vo_dashboard(session, vo, day)
        t = inner.totals
        dates = [r.last_meeting_on for r in inner.groups if r.last_meeting_on]
        seals = [r.last_seal_on for r in inner.groups if r.last_seal_on]
        rows.append(GroupHealth(
            group_id=vo.id, name=vo.name, kind=vo.kind, status=vo.status, members=t["members"],
            savings=t["savings"], loans_out=t["loans_out"], cash=t["cash"],
            last_meeting_on=max(dates) if dates else None, days_since_meeting=None,
            meetings_held=sum(r.meetings_held for r in inner.groups),
            last_seal_on=max(seals) if seals else None, unsealed_meetings=t["unsealed_meetings"],
            cash_gap=None, borrowers=t["borrowers"], late_borrowers=t["late_borrowers"], overdue=t["overdue"],
            long_overdue_borrowers=sum(r.long_overdue_borrowers for r in inner.groups),
            open_flags=t["open_flags"], panchasutra_ok=0, panchasutra_known=0,
            cif_outstanding=t["cif_outstanding"], cif_late=t["cif_late"],
            cif_days_late=max((r.cif_days_late for r in inner.groups), default=0),
            disputes_waiting=t["disputes_waiting"], alerts=inner.alerts))
        alerts += inner.alerts
    return Dashboard(clf.id, clf.name, clf.kind, rows, _totals(rows), alerts)


def dashboard(session: Session, group: Group, day: date) -> Dashboard:
    return clf_dashboard(session, group, day) if group.kind == "clf" else vo_dashboard(session, group, day)
