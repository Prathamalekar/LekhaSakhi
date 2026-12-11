"""`scan_anomalies`: odd patterns in a group's books, for a person to look at.

A flag accuses nobody. It says what was seen, in plain words, and a bookkeeper, office bearer or
CRP clears it with a note of what they found. What is looked for (the spec's list):

- cash_gap: a meeting whose counted cash differed from the books.
- many_corrections: a meeting with MANY_CORRECTIONS or more of its entries reversed.
- same_amounts: SAME_RUN or more turns in a row with one same amount that is not the bylaws'
  compulsory savings (everyone paying exactly the savings is normal).
- absent_paid: money credited to a member marked absent, with nobody recorded as bringing it.
- office_bearer_loan: a loan to a serving office bearer above the bylaws' loan limit (max_loan;
  where the bylaws set none, the large-loan size, large_loan_from).

`scan_sync_health` looks at the group's phones: events the server refused in the last week
(phone_refused), and a group phone silent for SILENT_DAYS (phone_silent). The nightly chain check
raises books_broken (`books_flag`).

Scanning again is safe: a flag is stored once per group, rule and subject (database key
trust_flag_once). An open one is refreshed; a cleared one stays cleared.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.phrases import Line, count_line, say
from ..core.time import now
from ..identity.models import Device, Role
from ..identity.roles import OFFICE_BEARER_ROLES
from ..ledger.models import JournalEntry, Posting
from ..ledger.postings import REVERSAL, TURN
from ..loans.models import Loan
from ..meetings.models import Attendance, Meeting, Turn
from ..meetings.states import OPENING
from ..models import Member
from ..registry.bylaws import bylaws_on
from ..sync.models import DeviceEvent
from .models import CLEARED, OPEN, TrustFlag

SAME_RUN = 6                      # turns in a row with one same amount
MANY_CORRECTIONS = 3              # reversed entries in one meeting
SILENT_DAYS = 35                  # a group phone not heard from (a monthly group meets within this)
REFUSED_WINDOW = timedelta(days=7)
RULES = ("cash_gap", "many_corrections", "same_amounts", "absent_paid", "office_bearer_loan",
         "phone_refused", "phone_silent", "books_broken")


@dataclass(frozen=True)
class Found:
    rule: str
    subject: str
    meeting_id: str | None = None
    member_id: str | None = None
    detail: dict = field(default_factory=dict)


def raise_flags(session: Session, group_id: str, found: list[Found]) -> list[TrustFlag]:
    """Store what was found, once per rule and subject. Returns its flags, open or cleared."""
    if not found:
        return []
    at = now()
    table = TrustFlag.__table__  # type: ignore[attr-defined]
    for f in found:
        stmt = insert(table).values(
            id=new_id(), group_id=group_id, rule=f.rule, subject=f.subject, meeting_id=f.meeting_id,
            member_id=f.member_id, detail=json.dumps(f.detail, sort_keys=True), status=OPEN, first_seen_at=at,
            last_seen_at=at, note="")
        session.execute(stmt.on_conflict_do_update(
            constraint="trust_flag_once", set_={"last_seen_at": at, "detail": stmt.excluded.detail},
            where=table.c.status == OPEN))
    session.flush()
    subjects = {(f.rule, f.subject) for f in found}
    rows = session.exec(select(TrustFlag).where(TrustFlag.group_id == group_id,
                                                TrustFlag.subject.in_([s for _, s in subjects]))).all()  # type: ignore[attr-defined]
    for row in rows:
        session.refresh(row)
    return [r for r in rows if (r.rule, r.subject) in subjects]


# ---- What is looked for ------------------------------------------------------------------------

def _turn_totals(session: Session, meeting: Meeting) -> list[tuple[JournalEntry, int]]:
    """The meeting's turn entries that still stand, in order, each with its total."""
    entries = session.exec(select(JournalEntry).where(JournalEntry.meeting_id == meeting.id, JournalEntry.kind == TURN)
                           .order_by(JournalEntry.seq)).all()
    if not entries:
        return []
    ids = [e.id for e in entries]
    reversed_ids = set(session.exec(select(JournalEntry.reverses_id).where(JournalEntry.reverses_id.in_(ids))).all())  # type: ignore[union-attr]
    totals = dict(session.exec(select(Posting.entry_id, func.sum(Posting.debit)).where(Posting.entry_id.in_(ids))  # type: ignore[attr-defined]
                               .group_by(Posting.entry_id)).all())
    return [(e, int(totals.get(e.id, 0))) for e in entries if e.id not in reversed_ids]


def _same_runs(meeting: Meeting, turns: list[tuple[JournalEntry, int]], savings: int) -> list[Found]:
    out, run = [], []

    def close() -> None:
        if len(run) >= SAME_RUN and run[0][1] != savings:
            out.append(Found("same_amounts", f"{meeting.id}:{run[0][0].seq}", meeting.id, detail={
                "number": meeting.number, "count": len(run), "amount": run[0][1], "first_seq": run[0][0].seq}))

    for item in turns:
        if run and item[1] != run[-1][1]:
            close()
            run = []
        run.append(item)
    close()
    return out


def _absent_paid(session: Session, meeting: Meeting, turns: list[tuple[JournalEntry, int]]) -> list[Found]:
    marks = {a.member_id: a for a in session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id)).all()}
    brought = {t.member_id for t in session.exec(select(Turn).where(Turn.meeting_id == meeting.id,
                                                                    Turn.paid_by_member_id.is_not(None))).all()}  # type: ignore[union-attr]
    out, seen = [], set()
    for entry, _ in turns:
        mark = marks.get(entry.member_id or "")
        if mark is None or mark.present or mark.paid_by_member_id or entry.member_id in brought or entry.member_id in seen:
            continue
        seen.add(entry.member_id)
        out.append(Found("absent_paid", f"{meeting.id}:{entry.member_id}", meeting.id, entry.member_id,
                         {"number": meeting.number}))
    return out


def _meeting_findings(session: Session, meeting: Meeting) -> list[Found]:
    out = []
    if meeting.counted_cash is not None and meeting.expected_cash is not None \
            and meeting.counted_cash != meeting.expected_cash:
        out.append(Found("cash_gap", meeting.id, meeting.id, detail={
            "number": meeting.number, "difference": meeting.counted_cash - meeting.expected_cash,
            "reason_given": bool(meeting.cash_reason)}))
    corrections = session.exec(select(func.count()).select_from(JournalEntry).where(
        JournalEntry.meeting_id == meeting.id, JournalEntry.kind == REVERSAL)).one()
    if corrections >= MANY_CORRECTIONS:
        out.append(Found("many_corrections", meeting.id, meeting.id,
                         detail={"number": meeting.number, "count": int(corrections)}))
    turns = _turn_totals(session, meeting)
    savings = bylaws_on(session, meeting.group_id, meeting.date).rules.compulsory_savings
    return out + _same_runs(meeting, turns, savings) + _absent_paid(session, meeting, turns)


def _serving(roles: list[Role], member_id: str, at: datetime) -> str | None:
    for r in roles:
        if r.member_id == member_id and r.started_at <= at and (r.ended_at is None or r.ended_at > at):
            return r.role
    return None


def _loan_findings(session: Session, group_id: str, start: date, end: date) -> list[Found]:
    roles = list(session.exec(select(Role).where(Role.group_id == group_id,
                                                 Role.role.in_(OFFICE_BEARER_ROLES))).all())  # type: ignore[attr-defined]
    loans = session.exec(select(Loan).where(Loan.group_id == group_id, Loan.disbursed_on >= start,
                                            Loan.disbursed_on <= end, Loan.status != "reversed")).all()
    out = []
    for loan in loans:
        role = _serving(roles, loan.member_id, loan.created_at)
        if role is None:
            continue
        rules = bylaws_on(session, group_id, loan.disbursed_on).rules
        # max_loan is the largest allowed; large_loan_from is "this size or more".
        over = loan.amount > rules.max_loan if rules.max_loan else \
            bool(rules.large_loan_from) and loan.amount >= rules.large_loan_from
        if over:
            out.append(Found("office_bearer_loan", loan.id, member_id=loan.member_id, detail={
                "amount": loan.amount, "limit": rules.max_loan or rules.large_loan_from, "role": role}))
    return out


def scan_anomalies(session: Session, group_id: str, start: date, end: date) -> list[TrustFlag]:
    """`scan_anomalies`: the group's meetings dated, and loans paid, from `start` to `end`.
    Returns the open flags for what was found (a cleared one is not raised again)."""
    if end < start:
        fail("period_backwards", "trust_period_backwards", 422)
    meetings = session.exec(select(Meeting).where(Meeting.group_id == group_id, Meeting.date >= start,
                                                  Meeting.date <= end, Meeting.status != OPENING)
                            .order_by(Meeting.number)).all()
    found = [f for m in meetings for f in _meeting_findings(session, m)]
    found += _loan_findings(session, group_id, start, end)
    return [f for f in raise_flags(session, group_id, found) if f.status == OPEN]


def scan_sync_health(session: Session, group_id: str, at: datetime | None = None) -> list[TrustFlag]:
    """The hourly sync health check: refused events in the last week, and silent group phones."""
    at = at or now()
    found = []
    refused = session.exec(select(DeviceEvent.device_id, func.count(), func.max(DeviceEvent.id)).where(
        DeviceEvent.group_id == group_id, DeviceEvent.status == "refused",
        DeviceEvent.received_at >= at - REFUSED_WINDOW).group_by(DeviceEvent.device_id)).all()
    for device_id, count, last in refused:
        found.append(Found("phone_refused", f"{device_id}:{last}", detail={"device_id": device_id, "count": int(count)}))
    phones = session.exec(select(Device).where(Device.group_id == group_id, Device.kind == "group_phone",
                                               Device.revoked_at.is_(None))).all()  # type: ignore[union-attr]
    for phone in phones:
        last = session.exec(select(DeviceEvent).where(DeviceEvent.device_id == phone.id)
                            .order_by(DeviceEvent.received_at.desc()).limit(1)).first()  # type: ignore[attr-defined]
        if last is not None and last.received_at < at - timedelta(days=SILENT_DAYS):
            found.append(Found("phone_silent", f"{phone.id}:{last.id}", detail={
                "device_id": phone.id, "days": (at - last.received_at).days}))
    return [f for f in raise_flags(session, group_id, found) if f.status == OPEN]


def books_flag(session: Session, group_id: str, problem: str, seq: int | None) -> TrustFlag:
    """The nightly chain check found the books changed: one flag per problem and place."""
    return raise_flags(session, group_id, [Found("books_broken", f"{problem}:{seq or 0}",
                                                 detail={"problem": problem, "seq": seq})])[0]


# ---- Reading and clearing ----------------------------------------------------------------------

def flags_of(session: Session, group_id: str, status: str | None = OPEN) -> list[TrustFlag]:
    query = select(TrustFlag).where(TrustFlag.group_id == group_id)
    if status:
        query = query.where(TrustFlag.status == status)
    return list(session.exec(query.order_by(TrustFlag.first_seen_at.desc(), TrustFlag.id.desc())).all())  # type: ignore[attr-defined]


def clear_flag(session: Session, flag_id: str, note: str, *, cleared_by: str) -> TrustFlag:
    """A person looked and says what they found. The flag stays, marked cleared."""
    flag = session.get(TrustFlag, flag_id)
    if flag is None:
        raise api_error("unknown_flag", "trust_unknown_flag", 404)
    if flag.status != OPEN:
        fail("flag_cleared", "trust_flag_cleared", 409)
    clean = " ".join(note.split())[:300]
    if not clean:
        fail("note_needed", "trust_note_needed", 422)
    flag.status, flag.cleared_by, flag.cleared_at, flag.note = CLEARED, cleared_by, now(), clean
    session.add(flag)
    session.flush()
    return flag


def _name(session: Session, member_id: str | None) -> tuple[str, str]:
    from ..meetings.turns import name_of

    member = session.get(Member, member_id) if member_id else None
    return name_of(member) if member is not None else ("", "")


def flag_line(session: Session, flag: TrustFlag) -> Line:
    """What was seen, in plain words. Built when read: the row keeps no names."""
    d = json.loads(flag.detail)
    if flag.rule == "cash_gap":
        key = "trust_flag_cash_short" if d["difference"] < 0 else "trust_flag_cash_over"
        return say(key, number=count_line(d["number"]), amount=abs(d["difference"]))
    if flag.rule == "many_corrections":
        return say("trust_flag_many_corrections", number=count_line(d["number"]), count=count_line(d["count"]))
    if flag.rule == "same_amounts":
        return say("trust_flag_same_amounts", number=count_line(d["number"]), count=count_line(d["count"]),
                   amount=d["amount"])
    if flag.rule == "absent_paid":
        return say("trust_flag_absent_paid", number=count_line(d["number"]), name=_name(session, flag.member_id))
    if flag.rule == "office_bearer_loan":
        return say("trust_flag_office_bearer_loan", name=_name(session, flag.member_id), amount=d["amount"],
                   limit=d["limit"])
    if flag.rule == "phone_refused":
        return say("trust_flag_phone_refused", count=count_line(d["count"]))
    if flag.rule == "phone_silent":
        return say("trust_flag_phone_silent", days=count_line(d["days"]))
    return say("trust_flag_books_broken")


def open_counts(flags: list[TrustFlag]) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for f in flags:
        counts[f.rule] += 1
    return dict(counts)
