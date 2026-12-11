"""What a meeting must cover (`build_agenda`) and what each member owes today (`dues_of`).

Dues come from the bylaws in force on the meeting's date (registry.bylaws_on):
- savings: the compulsory amount (the voluntary amount is offered, not owed);
- instalment with interest: the interest due on her loan this meeting. Until the loans module
  gives each loan a schedule, no principal instalment is fixed: whatever she pays above the
  interest reduces her loan;
- fines: the late or absence fine for this meeting, from her attendance;
- arrears: compulsory savings and fines from earlier meetings that were not paid, counted from
  the meetings held since she joined. Unpaid interest is not carried forward (ledger.engine).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func
from sqlmodel import Session, select

from ..approvals.models import WAITING, Proposal
from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..voice.readback import date_line
from ..ledger.accounts import BORROWING, accounts_by_code
from ..ledger.engine import CONFIRMED, interest_due
from ..ledger.positions import balance_of, positions
from ..loans.group_loans import group_dues
from ..loans.repayment import owed_now
from ..loans.requests import UNDECIDED, requests_of
from ..models import MeetingNotes, Transaction
from ..registry.bylaws import Rules, bylaws_on, history
from ..registry.models import Member
from .attendance import ACTIVE, active_members, marks_of
from .lifecycle import held_meetings, last_unsealed
from .models import Attendance, Meeting
from .schedule import next_planned
from .turns import name_of


@dataclass(frozen=True)
class Dues:
    member_id: str
    savings: int            # compulsory savings for this meeting
    voluntary: int          # the bylaws' voluntary amount, if she wants to add it
    interest: int           # interest due on her loan this meeting
    instalment: int         # instalment with interest: her schedules' overdue and due today, or interest only
    fines: int              # late or absence fine for this meeting
    arrears: int            # unpaid savings and fines from earlier meetings
    paid: dict[str, int] = field(default_factory=dict)   # confirmed in this meeting: savings, repayment, fine

    @property
    def total(self) -> int:
        return self.savings + self.instalment + self.fines + self.arrears

    @property
    def left(self) -> int:
        return max(self.total - sum(self.paid.values()), 0)


def _rules_on(session: Session, group_id: str):
    versions = history(session, group_id)
    cache: dict[date, Rules] = {}

    def rules(day: date) -> Rules:
        if day not in cache:
            cache[day] = bylaws_on(session, group_id, day).rules if versions else Rules()
        return cache[day]
    return rules


def _belongs(member: Member, day: date) -> bool:
    """She was a member on that day."""
    return (member.joined_on is None or member.joined_on <= day) and (member.left_on is None or member.left_on > day)


def _fine_for(rules: Rules, mark: Attendance | None) -> int:
    if mark is None:
        return 0
    if not mark.present:
        return rules.absence_fine
    return rules.late_fine if mark.late else 0


def _paid(session: Session, meeting_ids: list[str], member_ids: list[str]) -> dict[str, dict[str, int]]:
    """Confirmed amounts by member and row type over these meetings."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    if not meeting_ids or not member_ids:
        return out
    rows = session.exec(select(Transaction.member_id, Transaction.type, func.sum(Transaction.amount))
                        .where(Transaction.meeting_id.in_(meeting_ids),  # type: ignore[attr-defined]
                               Transaction.member_id.in_(member_ids),  # type: ignore[attr-defined]
                               Transaction.status == CONFIRMED)
                        .group_by(Transaction.member_id, Transaction.type)).all()
    for member_id, kind, amount in rows:
        out[member_id][kind] += int(amount)
    return out


def _arrears(session: Session, meeting: Meeting, members: list[Member]) -> dict[str, int]:
    """Savings and fines owed at the meetings held before this one, less what was paid in them."""
    earlier = held_meetings(session, meeting.group_id, before=meeting)
    rules = _rules_on(session, meeting.group_id)
    owed: dict[str, int] = defaultdict(int)
    fines_owed: dict[str, int] = defaultdict(int)
    marks = defaultdict(dict)
    if earlier:
        for a in session.exec(select(Attendance).where(
                Attendance.meeting_id.in_([m.id for m in earlier]))).all():  # type: ignore[attr-defined]
            marks[a.meeting_id][a.member_id] = a
    for m in earlier:
        r = rules(m.date)
        for member in members:
            if _belongs(member, m.date):
                owed[member.id] += r.compulsory_savings
                fines_owed[member.id] += _fine_for(r, marks[m.id].get(member.id))
    paid = _paid(session, [m.id for m in earlier], [m.id for m in members])
    return {member.id: max(owed[member.id] - paid[member.id]["savings"], 0)
            + max(fines_owed[member.id] - paid[member.id]["fine"], 0) for member in members}


def fines_owed(session: Session, group_id: str, member_id: str, on: date) -> int:
    """Late and absence fines from the meetings held on or before `on`, less the fines she paid in
    them. Feeds ledger.position_of's "fines due"."""
    member = session.get(Member, member_id)
    if member is None or member.group_id != group_id:
        return 0
    held = [m for m in held_meetings(session, group_id) if m.date <= on and _belongs(member, m.date)]
    if not held:
        return 0
    rules = _rules_on(session, group_id)
    marks = {a.meeting_id: a for a in session.exec(select(Attendance).where(
        Attendance.member_id == member_id, Attendance.meeting_id.in_([m.id for m in held]))).all()}  # type: ignore[attr-defined]
    owed = sum(_fine_for(rules(m.date), marks.get(m.id)) for m in held)
    paid = _paid(session, [m.id for m in held], [member_id])[member_id]["fine"]
    return max(owed - paid, 0)


def _dues(session: Session, meeting: Meeting, members: list[Member]) -> dict[str, Dues]:
    rules = bylaws_on(session, meeting.group_id, meeting.date).rules
    marks = marks_of(session, meeting)
    loans = {m: p.loan for m, p in positions(session, meeting.group_id).items()}
    arrears = _arrears(session, meeting, members)
    today = _paid(session, [meeting.id], [m.id for m in members])
    out = {}
    for member in members:
        owed = owed_now(session, meeting.group_id, member.id, meeting.date,
                        rate_percent=rules.loan_interest_percent_per_month, meetings_per_month=rules.meetings_per_month)
        if owed is None:
            interest = instalment = interest_due(loans.get(member.id, 0), rules.loan_interest_percent_per_month,
                                                 rules.meetings_per_month)
        else:
            interest, instalment = sum(a for k, a in owed if k == "interest"), sum(a for _, a in owed)
        paid = today[member.id]
        out[member.id] = Dues(member.id, savings=rules.compulsory_savings, voluntary=rules.voluntary_savings,
                              interest=interest, instalment=instalment, fines=_fine_for(rules, marks.get(member.id)),
                              arrears=arrears[member.id],
                              paid={"savings": paid["savings"], "repayment": paid["interest"] + paid["principal"],
                                    "fine": paid["fine"]})
    return out


def dues_of_members(session: Session, meeting: Meeting, members: list[Member]) -> dict[str, Dues]:
    """Each member's dues at this meeting, by member id (the meeting may be a planned one, unsaved)."""
    return _dues(session, meeting, members)


def dues_of(session: Session, meeting: Meeting, member_id: str) -> Dues:
    """What she owes today: savings, instalment with interest, fines and arrears."""
    member = session.get(Member, member_id)
    if member is None or member.group_id != meeting.group_id:
        raise api_error("unknown_member", "attendance_unknown_member", 422)
    if member.status != ACTIVE:
        fail("member_not_active", "attendance_member_inactive", 409)
    return _dues(session, meeting, [member])[member.id]


def dues_line(name: tuple[str, str], dues: Dues) -> Line:
    """"सुनीता जी: बचत सौ रुपये, किस्त पचास रुपये, कुल डेढ़ सौ रुपये।" Zero parts are not said."""
    parts = [say("dues_name", name=name)]
    for key, amount in (("dues_savings", dues.savings), ("dues_instalment", dues.instalment),
                        ("dues_fine", dues.fines), ("dues_arrears", dues.arrears)):
        if amount:
            parts.append(say(key, amount=amount))
    parts.append(say("dues_total", amount=dues.total) if dues.total else say("dues_nothing"))
    return Line(", ".join(p.speak for p in parts) + "।", ", ".join(p.show for p in parts) + ".")


@dataclass(frozen=True)
class AgendaItem:
    kind: str                         # dues | request | group_due | reminder
    line: Line
    member_id: str | None = None
    dues: Dues | None = None
    proposal_id: str | None = None


def build_agenda(session: Session, meeting: Meeting) -> list[AgendaItem]:
    """In order: each member's dues (those present first), requests waiting for a decision, what
    the group owes its VO or CLF, and reminders."""
    from ..approvals.proposals import describe

    members = active_members(session, meeting.group_id)
    marks = marks_of(session, meeting)
    dues = _dues(session, meeting, members)
    ordered = sorted(members, key=lambda m: (m.id in marks and not marks[m.id].present, m.id))
    items = [AgendaItem("dues", dues_line(name_of(m), dues[m.id]), m.id, dues[m.id]) for m in ordered]

    waiting = session.exec(select(Proposal).where(Proposal.group_id == meeting.group_id, Proposal.status == WAITING,
                                                  Proposal.kind.not_in(("meeting_open", "meeting_seal")))  # type: ignore[attr-defined]
                           .order_by(Proposal.created_at)).all()
    items += [AgendaItem("request", describe(session, p), p.for_member_id, proposal_id=p.id) for p in waiting]

    for request in requests_of(session, meeting.group_id, today=meeting.date):
        if request.status in UNDECIDED:
            asker = name_of(session.get(Member, request.member_id))
            items.append(AgendaItem("request", say("agenda_loan_request", name=asker, amount=request.amount,
                                                   purpose=Line(request.purpose, request.purpose)), request.member_id))

    # What the group owes: by its recorded loans' schedules (loans.group_dues), else what the books show.
    scheduled = group_dues(session, meeting.group_id, meeting.date)
    recorded = {d["institution"] for d in scheduled["loans"]}
    for institution, amount in scheduled["by_lender"].items():
        if amount > 0:
            items.append(AgendaItem("group_due", say("agenda_group_due", institution=Line(institution, institution),
                                                     amount=amount)))
    accounts = accounts_by_code(session, meeting.group_id)
    for institution, code in BORROWING.items():
        owed = balance_of(session, accounts[code]) if code in accounts and institution not in recorded else 0
        if owed > 0:
            items.append(AgendaItem("group_due", say("agenda_group_due", institution=Line(institution, institution),
                                                     amount=owed)))

    unsealed = last_unsealed(session, meeting.group_id, meeting)
    if unsealed is not None:
        items.append(AgendaItem("reminder", say("agenda_unsealed", date=date_line(unsealed.date))))
        notes = session.exec(select(MeetingNotes).where(MeetingNotes.meeting_id == unsealed.id,
                                                        MeetingNotes.status == "approved")).first()
        if notes is None:
            items.append(AgendaItem("reminder", say("agenda_notes_pending", date=date_line(unsealed.date))))
    for member in session.exec(select(Member).where(Member.group_id == meeting.group_id,
                                                    Member.settlement_pending == True)  # noqa: E712
                               .order_by(Member.id)).all():
        items.append(AgendaItem("reminder", say("agenda_settlement", name=name_of(member)), member.id))
    upcoming = next_planned(session, meeting.group_id, meeting.date)
    if upcoming is not None:
        items.append(AgendaItem("reminder", say("agenda_next_meeting", date=date_line(upcoming))))
    return items
