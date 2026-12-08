"""A meeting's life: opening quorum, the money part, the cash count, close and seal.

    opening ──3 office bearers sign (or 2 + a spoken reason)──▶ open
    open ──cash counted, any difference explained, no proposal waiting──▶ closed
    closed ──3 office bearers sign the seal──▶ sealed

Turns (meetings' today's routes) happen only while it is open. Money proposals made in the
meeting must be decided before it closes. The seal ties the meeting to the books' hash chain.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, select

from ..approvals.models import APPROVE, OPEN_STATUSES, WAITING, Proposal
from ..approvals.proposals import (cancel, create_proposal, executor, open_proposals, payload_of,
                                   signatures_of)
from ..core.errors import fail
from ..core.money import rupees
from ..core.time import now
from ..ledger.accounts import CASH
from ..ledger.models import Account, JournalEntry, Posting
from ..ledger.postings import reverse
from ..ledger.seals import seal_payload, store_seal
from ..models import Attendance, Meeting, MeetingNotes, Transaction

OPENING, OPEN, CLOSED, SEALED = "opening", "open", "closed", "sealed"
REGULAR, CUTOFF = "regular", "cutoff"
NOTES = {"500": 500, "200": 200, "100": 100, "50": 50, "20": 20, "10": 10}
COINS = "coins"
TWO_WITH_REASON = 2


def current_meeting(session: Session, group_id: str) -> Meeting | None:
    """The meeting being opened or held now. Only one per group."""
    return session.exec(select(Meeting).where(Meeting.group_id == group_id,
                                              Meeting.status.in_((OPENING, OPEN)))  # type: ignore[attr-defined]
                        .order_by(Meeting.number.desc())).first()  # type: ignore[attr-defined]


def proposal_for(session: Session, meeting: Meeting, kind: str) -> Proposal | None:
    return session.exec(select(Proposal).where(Proposal.meeting_id == meeting.id, Proposal.kind == kind)
                        .order_by(Proposal.created_at.desc())).first()  # type: ignore[attr-defined]


def open_meeting(session: Session, group_id: str, day: date, *, requested_by: str, start_new: bool = False,
                 meeting_type: str = REGULAR) -> tuple[Meeting, bool]:
    """Start a meeting: it waits for the office bearers' opening signatures. Returns (meeting, resumed)."""
    if meeting_type not in (REGULAR, CUTOFF):
        fail("unknown_type", "meeting_unknown_type", 422)
    existing = current_meeting(session, group_id)
    if existing is not None and start_new:
        abandon(session, existing)
        existing = None
    if existing is not None:
        return existing, True
    last = session.exec(select(func.max(Meeting.number)).where(Meeting.group_id == group_id)).one()
    meeting = Meeting(group_id=group_id, number=(last or 0) + 1, type=meeting_type, date=day, status=OPENING)
    session.add(meeting)
    session.flush()
    create_proposal(session, group_id, "meeting_open", {"meeting_id": meeting.id, "number": meeting.number,
                                                        "date": day.isoformat(), "type": meeting_type},
                    requested_by=requested_by, meeting_id=meeting.id)
    return meeting, False


def abandon(session: Session, meeting: Meeting) -> None:
    """Close a meeting left open (a fresh one is starting): its waiting proposals are cancelled,
    its pending turns never count, its confirmed ones stay. It can still be sealed later."""
    for p in open_proposals(session, meeting.group_id, meeting.id):
        cancel(session, p, "meeting closed")
    meeting.expected_cash = cash_to_count(session, meeting)
    meeting.status, meeting.closed_at = CLOSED, now()
    session.add(meeting)
    session.flush()


@executor("meeting_open")
def _confirm_opening(session: Session, p: Proposal) -> dict[str, Any]:
    """Three different office bearers who are present have signed: the meeting is open and verified."""
    meeting = session.get(Meeting, p.meeting_id)
    if meeting is None or meeting.status != OPENING:
        fail("not_opening", "meeting_not_opening", 409)
    meeting.status, meeting.verified, meeting.opened_at = OPEN, True, now()
    session.add(meeting)
    return {"meeting_id": meeting.id, "verified": True}


def open_with_reason(session: Session, meeting: Meeting, reason: str) -> Meeting:
    """Only two office bearers came: with a spoken reason the meeting opens, marked unverified."""
    if meeting.status != OPENING:
        fail("not_opening", "meeting_not_opening", 409)
    clean = " ".join(reason.split())
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    p = proposal_for(session, meeting, "meeting_open")
    approvals = sum(s.decision == APPROVE for s in signatures_of(session, p)) if p else 0
    if p is None or p.status != WAITING or approvals < TWO_WITH_REASON:
        fail("too_few", "meeting_two_needed", 409)
    cancel(session, p, f"opened by two: {clean}")
    meeting.status, meeting.verified, meeting.opening_reason, meeting.opened_at = OPEN, False, clean[:500], now()
    session.add(meeting)
    session.flush()
    return meeting


# ---- Money in the meeting ----------------------------------------------------------------------

def meeting_entries(session: Session, meeting: Meeting) -> list[JournalEntry]:
    return list(session.exec(select(JournalEntry).where(JournalEntry.meeting_id == meeting.id)
                             .order_by(JournalEntry.seq)).all())


def expected_cash(session: Session, meeting: Meeting) -> int:
    """Cash that should be in hand from this meeting: everything paid in, less everything paid out."""
    d, c = session.exec(
        select(func.coalesce(func.sum(Posting.debit), 0), func.coalesce(func.sum(Posting.credit), 0))
        .join(JournalEntry, JournalEntry.id == Posting.entry_id).join(Account, Account.id == Posting.account_id)
        .where(JournalEntry.meeting_id == meeting.id, Account.code == CASH)).one()
    return int(d) - int(c)


def cash_to_count(session: Session, meeting: Meeting) -> int:
    """What the treasurer should find from this meeting. When more was paid out than came in, the
    rest came from the cash box; the cash box's own book (opening, in, out, closing) arrives with
    the Bank and cash stage, so until then that part is not counted here."""
    return max(expected_cash(session, meeting), 0)


def count_from_notes(notes: dict[str, int]) -> int:
    """The note counter's total: 500, 200, 100, 50, 20 and 10 rupee notes, plus coins in rupees."""
    total = 0
    for key, count in notes.items():
        if key == COINS:
            total += rupees(count, "coins")
        elif key in NOTES:
            total += NOTES[key] * rupees(count, f"{key} notes")
        else:
            fail("unknown_note", "cash_unknown_note", 422)
    return total


@dataclass(frozen=True)
class CashCount:
    expected: int
    counted: int
    difference: int        # expected - counted: positive = short, negative = extra
    matches: bool
    explained: bool        # a difference came with a spoken reason
    closed: bool
    waiting: int           # proposals still to decide before closing


def count_cash(session: Session, meeting: Meeting, *, counted: int | None, notes: dict[str, int] | None,
               reason: str = "") -> CashCount:
    """Check the cash box. A match, or a difference with its reason, closes the money part."""
    if meeting.status != OPEN:
        fail("meeting_closed", "meeting_not_open", 409)
    if notes:
        from_notes = count_from_notes(notes)
        if counted is not None and counted != from_notes:
            fail("count_mismatch", "cash_count_mismatch", 422)
        counted = from_notes
    if counted is None:
        fail("count_needed", "cash_count_needed", 422)
    rupees(counted, "counted cash")
    expected = cash_to_count(session, meeting)
    difference = expected - counted
    clean = " ".join(reason.split())
    meeting.expected_cash, meeting.counted_cash = expected, counted
    meeting.note_counts = json.dumps(notes or {}, sort_keys=True)
    meeting.cash_reason = clean[:500] if difference else ""
    session.add(meeting)
    session.flush()
    waiting = len(open_proposals(session, meeting.group_id, meeting.id))
    closed = False
    if (difference == 0 or clean) and waiting == 0:
        close_meeting(session, meeting)
        closed = True
    return CashCount(expected, counted, difference, difference == 0, bool(clean) and difference != 0, closed, waiting)


def close_meeting(session: Session, meeting: Meeting) -> Meeting:
    """End the money part. Refused while proposals wait or the cash is unexplained."""
    if meeting.status != OPEN:
        fail("meeting_closed", "meeting_not_open", 409)
    if open_proposals(session, meeting.group_id, meeting.id):
        fail("proposals_waiting", "meeting_proposals_waiting", 409)
    if meeting.counted_cash is None or (meeting.counted_cash != cash_to_count(session, meeting)
                                        and not meeting.cash_reason):
        fail("cash_unexplained", "meeting_cash_unexplained", 409)
    meeting.status, meeting.closed_at = CLOSED, now()
    session.add(meeting)
    session.flush()
    return meeting


# ---- The seal ----------------------------------------------------------------------------------

def present_ids(session: Session, meeting: Meeting) -> list[str]:
    rows = session.exec(select(Attendance).where(Attendance.meeting_id == meeting.id,
                                                 Attendance.present == True)).all()  # noqa: E712
    return sorted(a.member_id for a in rows)


def notes_hash(session: Session, meeting: Meeting) -> str | None:
    """The approved notes' hash, if the notes were approved before the seal."""
    row = session.exec(select(MeetingNotes).where(MeetingNotes.meeting_id == meeting.id,
                                                  MeetingNotes.status == "approved")
                       .order_by(MeetingNotes.version.desc())).first()  # type: ignore[attr-defined]
    return hashlib.sha256(row.notes_json.encode("utf-8")).hexdigest() if row else None


def meeting_summary(session: Session, meeting: Meeting) -> dict[str, Any]:
    """Totals by head and by member, cash in and out, attendance: what the seal covers."""
    rows = session.exec(select(Transaction).where(Transaction.meeting_id == meeting.id,
                                                  Transaction.status == "confirmed")).all()
    by_head = {"savings": 0, "interest": 0, "principal": 0, "fine": 0}
    by_member: dict[str, int] = {}
    for r in rows:
        by_head[r.type] += r.amount
        by_member[r.member_id] = by_member.get(r.member_id, 0) + r.amount
    entries = meeting_entries(session, meeting)
    return {"meeting_id": meeting.id, "number": meeting.number, "date": meeting.date.isoformat(),
            "type": meeting.type, "verified": meeting.verified, "opening_reason": meeting.opening_reason,
            "present": present_ids(session, meeting), "totals": by_head, "by_member": by_member,
            "collected": sum(by_head.values()), "cash_expected": expected_cash(session, meeting),
            "counted_cash": meeting.counted_cash or 0, "cash_reason": meeting.cash_reason,
            "entries": [e.seq for e in entries], "notes_hash": notes_hash(session, meeting),
            **_cutoff_part(session, meeting)}


def _cutoff_part(session: Session, meeting: Meeting) -> dict[str, Any]:
    """A cut-off meeting's seal also covers the verified sheet it came from."""
    if meeting.type != CUTOFF:
        return {}
    from ..registry.cutoff_import import sheet_for_meeting

    sheet = sheet_for_meeting(session, meeting.id)
    return {"cutoff_sheet_hash": sheet.sheet_hash if sheet else None}


def propose_seal(session: Session, meeting: Meeting, *, requested_by: str) -> Proposal:
    """Ask the office bearers to seal a closed meeting. A waiting seal with nobody's signature yet
    is replaced if anything it covers has changed (for example the notes were approved since)."""
    if meeting.status != CLOSED:
        fail("not_closed", "meeting_not_closed", 409)
    payload = seal_payload(session, meeting.group_id, meeting_summary(session, meeting))
    waiting = proposal_for(session, meeting, "meeting_seal")
    if waiting is not None and waiting.status in OPEN_STATUSES:
        if payload_of(waiting) == payload or signatures_of(session, waiting):
            return waiting
        cancel(session, waiting, "replaced")
    return create_proposal(session, meeting.group_id, "meeting_seal", payload, requested_by=requested_by,
                           meeting_id=meeting.id)


@executor("meeting_seal")
def _seal(session: Session, p: Proposal) -> dict[str, Any]:
    meeting = session.get(Meeting, p.meeting_id)
    if meeting is None or meeting.status != CLOSED:
        fail("not_closed", "meeting_not_closed", 409)
    seal = store_seal(session, meeting.group_id, meeting.id, payload_of(p), p.id)
    meeting.status, meeting.sealed_at = SEALED, now()
    session.add(meeting)
    return {"seal_id": seal.id, "seq": seal.seq, "hash": seal.payload_hash}


# ---- Corrections -------------------------------------------------------------------------------

def propose_correction(session: Session, group_id: str, entry_id: str, reason: str, *, requested_by: str) -> Proposal:
    """A real mistake is fixed by reversing its entry, in an open meeting, with two office bearers."""
    entry = session.get(JournalEntry, entry_id)
    if entry is None or entry.group_id != group_id:
        fail("unknown_entry", "ledger_unknown_entry", 404)
    if entry.kind in ("reversal", "opening"):
        fail("cannot_reverse", "ledger_cannot_reverse", 409)
    clean = " ".join(reason.split())
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    meeting = current_meeting(session, group_id)
    amount = sum(p.debit for p in session.exec(select(Posting).where(Posting.entry_id == entry.id)).all())
    return create_proposal(session, group_id, "correction",
                           {"entry_id": entry.id, "entry_seq": entry.seq, "amount": amount, "reason": clean[:300]},
                           requested_by=requested_by, meeting_id=meeting.id if meeting else None,
                           for_member_id=entry.member_id)


@executor("correction")
def _correct(session: Session, p: Proposal) -> dict[str, Any]:
    """Reverse the entry; if it was a turn, her rows become "corrected" and she can pay again."""
    data = payload_of(p)
    undo = reverse(session, data["entry_id"], reason=data["reason"], created_by=p.requested_by, proposal_id=p.id)
    rows = session.exec(select(Transaction).where(Transaction.entry_id == data["entry_id"])).all()
    for row in rows:
        row.status = "corrected"
        session.add(row)
    return {"reversal_id": undo.id, "rows": [r.id for r in rows]}
