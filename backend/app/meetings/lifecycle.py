"""A meeting's life: open it, check the opening quorum, close the money part.

    opening ──3 office bearers sign (or 2 + a spoken reason)──▶ open
    open ──cash counted (cash_check), any difference explained, no proposal waiting──▶ closed
    closed ──3 office bearers sign the seal (seal)──▶ sealed

Turns and group money happen only while it is open. Money proposals made in the meeting must be
decided before it closes; a turn or a group transaction still waiting for "haan" at the close
never counts. Only one meeting per group is being opened or held at a time.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import func
from sqlmodel import Session, select

from ..approvals.models import APPROVE, EXECUTED, WAITING, Proposal
from ..approvals.proposals import cancel, create_proposal, executor, open_proposals, signatures_of
from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.time import now
from ..ledger.accounts import BANK, CASH, accounts_by_code
from ..ledger.positions import balance_of
from .cash_check import cash_to_count
from .group_transactions import cancel_pending
from .models import Meeting
from .states import CLOSED, CUTOFF, HELD, OPEN, OPENING, REGULAR, SEALED, clean_text  # noqa: F401  (re-exported)
from .turns import end_turns

TWO_WITH_REASON = 2


def get_meeting(session: Session, meeting_id: str) -> Meeting:
    meeting = session.get(Meeting, meeting_id)
    if meeting is None:
        raise api_error("unknown_meeting", "meeting_unknown", 404)
    return meeting


def current_meeting(session: Session, group_id: str) -> Meeting | None:
    """The meeting being opened or held now. Only one per group."""
    return session.exec(select(Meeting).where(Meeting.group_id == group_id,
                                              Meeting.status.in_((OPENING, OPEN)))  # type: ignore[attr-defined]
                        .order_by(Meeting.number.desc())).first()  # type: ignore[attr-defined]


def proposal_for(session: Session, meeting: Meeting, kind: str) -> Proposal | None:
    return session.exec(select(Proposal).where(Proposal.meeting_id == meeting.id, Proposal.kind == kind)
                        .order_by(Proposal.created_at.desc())).first()  # type: ignore[attr-defined]


def open_meeting(session: Session, group_id: str, day: date, *, requested_by: str, today: date,
                 device_id: str | None = None, start_new: bool = False,
                 meeting_type: str = REGULAR, id: str | None = None,
                 open_signatures: int | None = None) -> tuple[Meeting, bool]:
    """Start a meeting: it waits for the office bearers' opening signatures. Returns (meeting, resumed).
    The next number is automatic; the date cannot be in the future or before the last meeting."""
    if meeting_type not in (REGULAR, CUTOFF):
        fail("unknown_type", "meeting_unknown_type", 422)
    existing = current_meeting(session, group_id)
    if existing is not None and start_new:
        abandon(session, existing)
        existing = None
    if existing is not None:
        return existing, True
    if day > today:
        fail("meeting_future", "meeting_future", 422)
    last = session.exec(select(Meeting).where(Meeting.group_id == group_id)
                        .order_by(Meeting.number.desc())).first()  # type: ignore[attr-defined]
    if last is not None and day < last.date:
        fail("meeting_before_last", "meeting_before_last", 409)
    number = session.exec(select(func.max(Meeting.number)).where(Meeting.group_id == group_id)).one()
    meeting = Meeting(id=id or new_id(), group_id=group_id, number=(number or 0) + 1, type=meeting_type, date=day,
                      status=OPENING, device_id=device_id)
    session.add(meeting)
    session.flush()
    create_proposal(session, group_id, "meeting_open", {"meeting_id": meeting.id, "number": meeting.number,
                                                        "date": day.isoformat(), "type": meeting_type},
                    requested_by=requested_by, meeting_id=meeting.id, count=open_signatures)
    return meeting, False


@executor("meeting_open")
def _opened_by_three(session: Session, p: Proposal) -> dict[str, Any]:
    """Three different office bearers who are present have signed: the meeting is open and verified."""
    meeting = session.get(Meeting, p.meeting_id)
    if meeting is None or meeting.status != OPENING:
        raise api_error("not_opening", "meeting_not_opening", 409)
    meeting.status, meeting.verified, meeting.opened_at = OPEN, True, now()
    session.add(meeting)
    return {"meeting_id": meeting.id, "verified": True}


def confirm_opening(session: Session, meeting: Meeting, *, reason: str = "") -> Meeting:
    """Check the opening quorum. Three signatures open it verified (the third signature does it);
    with only two, her spoken reason opens it unverified."""
    if meeting.status == OPEN and not reason:
        return meeting
    if meeting.status != OPENING:
        fail("not_opening", "meeting_not_opening", 409)
    p = proposal_for(session, meeting, "meeting_open")
    if p is not None and p.status == EXECUTED:
        return meeting
    clean = clean_text(reason, 500)
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    approvals = sum(s.decision == APPROVE for s in signatures_of(session, p)) if p else 0
    if p is None or p.status != WAITING or approvals < TWO_WITH_REASON:
        raise api_error("too_few", "meeting_two_needed", 409)
    cancel(session, p, f"opened by two: {clean}")
    meeting.status, meeting.verified, meeting.opening_reason, meeting.opened_at = OPEN, False, clean, now()
    session.add(meeting)
    session.flush()
    return meeting


def _closing_balances(session: Session, meeting: Meeting) -> None:
    """The books' cash box and bank balances when the money part closes."""
    accounts = accounts_by_code(session, meeting.group_id)
    meeting.closing_cash = balance_of(session, accounts[CASH]) if CASH in accounts else 0
    meeting.closing_bank = balance_of(session, accounts[BANK]) if BANK in accounts else 0


def _finish(session: Session, meeting: Meeting) -> None:
    end_turns(session, meeting)
    cancel_pending(session, meeting)
    _closing_balances(session, meeting)
    meeting.status, meeting.closed_at = CLOSED, now()
    session.add(meeting)
    session.flush()


def abandon(session: Session, meeting: Meeting) -> None:
    """Close a meeting left open (a fresh one is starting): its waiting proposals are cancelled,
    its unconfirmed turns never count, its confirmed ones stay. It can still be sealed later."""
    for p in open_proposals(session, meeting.group_id, meeting.id):
        cancel(session, p, "meeting closed")
    meeting.expected_cash = cash_to_count(session, meeting)
    _finish(session, meeting)


def close_meeting(session: Session, meeting: Meeting) -> Meeting:
    """End the money part: it keeps the books' closing cash and bank, and the seal can be asked
    for. Refused while proposals wait or the cash is unexplained."""
    if meeting.status != OPEN:
        fail("meeting_closed", "meeting_not_open", 409)
    if open_proposals(session, meeting.group_id, meeting.id):
        fail("proposals_waiting", "meeting_proposals_waiting", 409)
    if meeting.counted_cash is None or (meeting.counted_cash != cash_to_count(session, meeting)
                                        and not meeting.cash_reason):
        fail("cash_unexplained", "meeting_cash_unexplained", 409)
    _finish(session, meeting)
    return meeting


def held_meetings(session: Session, group_id: str, before: Meeting | None = None) -> list[Meeting]:
    """Regular meetings whose money part is over, oldest first (before this one, if given)."""
    query = select(Meeting).where(Meeting.group_id == group_id, Meeting.type == REGULAR,
                                  Meeting.status.in_(HELD))  # type: ignore[attr-defined]
    if before is not None:
        query = query.where(Meeting.number < before.number)
    return list(session.exec(query.order_by(Meeting.number)).all())


def last_unsealed(session: Session, group_id: str, before: Meeting) -> Meeting | None:
    """An earlier meeting that closed but was never sealed."""
    return session.exec(select(Meeting).where(Meeting.group_id == group_id, Meeting.status == CLOSED,
                                              Meeting.number < before.number)
                        .order_by(Meeting.number.desc())).first()  # type: ignore[attr-defined]


def unsealed_between(session: Session, group_id: str, start, end) -> list[Meeting]:
    """Meetings dated in this range that hold money and are not sealed yet (open or closed).
    ledger.close_period refuses to close a period while any remain."""
    return list(session.exec(select(Meeting).where(Meeting.group_id == group_id, Meeting.date >= start,
                                                   Meeting.date <= end,
                                                   Meeting.status.in_((OPEN, CLOSED)))  # type: ignore[attr-defined]
                             .order_by(Meeting.number)).all())


__all__ = ["OPENING", "OPEN", "CLOSED", "SEALED", "REGULAR", "CUTOFF", "current_meeting", "proposal_for",
           "open_meeting", "confirm_opening", "abandon", "close_meeting", "held_meetings", "last_unsealed",
           "unsealed_between"]
