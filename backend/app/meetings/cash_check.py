"""The cash box check (`count_cash`): the treasurer's count, with the note counter, against what the
books say this meeting brought into the cash box. A match, or a difference with its spoken
reason, closes the money part once no proposal is waiting.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import func
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.money import rupees
from ..ledger.accounts import BANK, CASH
from ..ledger.models import Account, JournalEntry, Posting
from .models import Meeting
from .states import OPEN, clean_text

NOTES = {"500": 500, "200": 200, "100": 100, "50": 50, "20": 20, "10": 10}
COINS = "coins"


def movement(session: Session, meeting: Meeting, code: str) -> tuple[int, int]:
    """(in, out) of one group account over this meeting's entries."""
    d, c = session.exec(
        select(func.coalesce(func.sum(Posting.debit), 0), func.coalesce(func.sum(Posting.credit), 0))
        .join(JournalEntry, JournalEntry.id == Posting.entry_id).join(Account, Account.id == Posting.account_id)
        .where(JournalEntry.meeting_id == meeting.id, Account.code == code)).one()
    return int(d), int(c)


def expected_cash(session: Session, meeting: Meeting) -> int:
    """Cash that should be in hand from this meeting: everything paid in, less everything paid out."""
    cash_in, cash_out = movement(session, meeting, CASH)
    return cash_in - cash_out


def cash_to_count(session: Session, meeting: Meeting) -> int:
    """What the treasurer should find from this meeting. When more was paid out than came in, the
    rest came from the cash box; the cash box's own book (opening, in, out, closing) arrives with
    the Bank and cash stage, so until then that part is not counted here."""
    return max(expected_cash(session, meeting), 0)


def bank_movement(session: Session, meeting: Meeting) -> tuple[int, int]:
    return movement(session, meeting, BANK)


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
    from ..approvals.proposals import open_proposals
    from .lifecycle import close_meeting

    if meeting.status != OPEN:
        fail("meeting_closed", "meeting_not_open", 409)
    if notes:
        from_notes = count_from_notes(notes)
        if counted is not None and counted != from_notes:
            fail("count_mismatch", "cash_count_mismatch", 422)
        counted = from_notes
    if counted is None:
        raise api_error("count_needed", "cash_count_needed", 422)
    rupees(counted, "counted cash")
    expected = cash_to_count(session, meeting)
    difference = expected - counted
    clean = clean_text(reason, 500)
    meeting.expected_cash, meeting.counted_cash = expected, counted
    meeting.note_counts = json.dumps(notes or {}, sort_keys=True)
    meeting.cash_reason = clean if difference else ""
    session.add(meeting)
    session.flush()
    waiting = len(open_proposals(session, meeting.group_id, meeting.id))
    closed = False
    if (difference == 0 or clean) and waiting == 0:
        close_meeting(session, meeting)
        closed = True
    return CashCount(expected, counted, difference, difference == 0, bool(clean) and difference != 0, closed, waiting)
