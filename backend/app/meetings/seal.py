"""The meeting's totals (`meeting_summary`) and its seal (`seal_meeting`).

The seal covers the totals by head and by member, the cash and bank movement, the group
transactions, attendance, the closing balances and the books' hash at that moment. Three office
bearers sign it by default (approvals); it is stored in the hash chain (ledger.seals). Sending it
to the federation comes with the federation module.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import OPEN_STATUSES, Proposal
from ..approvals.proposals import cancel, create_proposal, executor, payload_of, signatures_of
from ..core.errors import api_error, fail
from ..core.time import now
from ..ledger.models import JournalEntry
from ..ledger.seals import seal_payload, store_seal
from ..models import MeetingNotes, Transaction
from .attendance import marks_of, present_ids
from .cash_check import bank_movement, expected_cash, movement
from .group_transactions import POSTED, of_meeting
from .models import Meeting
from .states import CLOSED, CUTOFF, SEALED
from ..ledger.accounts import CASH


def meeting_entries(session: Session, meeting: Meeting) -> list[JournalEntry]:
    return list(session.exec(select(JournalEntry).where(JournalEntry.meeting_id == meeting.id)
                             .order_by(JournalEntry.seq)).all())


def notes_hash(session: Session, meeting: Meeting) -> str | None:
    """The approved notes' hash, if the notes were approved before the seal."""
    row = session.exec(select(MeetingNotes).where(MeetingNotes.meeting_id == meeting.id,
                                                  MeetingNotes.status == "approved")
                       .order_by(MeetingNotes.version.desc())).first()  # type: ignore[attr-defined]
    return hashlib.sha256(row.notes_json.encode("utf-8")).hexdigest() if row else None


def meeting_summary(session: Session, meeting: Meeting) -> dict[str, Any]:
    """Totals by head and by member, cash and bank in and out, group transactions, attendance:
    what the seal covers."""
    rows = session.exec(select(Transaction).where(Transaction.meeting_id == meeting.id,
                                                  Transaction.status == "confirmed")).all()
    by_head = {"savings": 0, "interest": 0, "principal": 0, "fine": 0}
    by_member: dict[str, int] = {}
    for r in rows:
        by_head[r.type] += r.amount
        by_member[r.member_id] = by_member.get(r.member_id, 0) + r.amount
    marks = marks_of(session, meeting)
    cash_in, cash_out = movement(session, meeting, CASH)
    bank_in, bank_out = bank_movement(session, meeting)
    group = [{"id": g.id, "kind": g.kind, "amount": g.amount, "interest": g.interest, "mode": g.mode}
             for g in of_meeting(session, meeting) if g.status == POSTED]
    return {"meeting_id": meeting.id, "number": meeting.number, "date": meeting.date.isoformat(),
            "type": meeting.type, "verified": meeting.verified, "opening_reason": meeting.opening_reason,
            "present": present_ids(session, meeting),
            "late": sorted(m for m, a in marks.items() if a.present and a.late),
            "paid_by": {m: a.paid_by_member_id for m, a in sorted(marks.items()) if a.paid_by_member_id},
            "totals": by_head, "by_member": by_member, "collected": sum(by_head.values()),
            "group_transactions": group,
            "cash": {"in": cash_in, "out": cash_out}, "bank": {"in": bank_in, "out": bank_out},
            "cash_expected": expected_cash(session, meeting), "counted_cash": meeting.counted_cash or 0,
            "cash_reason": meeting.cash_reason, "closing_cash": meeting.closing_cash,
            "closing_bank": meeting.closing_bank,
            "entries": [e.seq for e in meeting_entries(session, meeting)], "notes_hash": notes_hash(session, meeting),
            **_cutoff_part(session, meeting)}


def _cutoff_part(session: Session, meeting: Meeting) -> dict[str, Any]:
    """A cut-off meeting's seal also covers the verified sheet it came from."""
    if meeting.type != CUTOFF:
        return {}
    from ..registry.cutoff_import import sheet_for_meeting

    sheet = sheet_for_meeting(session, meeting.id)
    return {"cutoff_sheet_hash": sheet.sheet_hash if sheet else None}


def _seal_proposal(session: Session, meeting: Meeting) -> Proposal | None:
    return session.exec(select(Proposal).where(Proposal.meeting_id == meeting.id, Proposal.kind == "meeting_seal")
                        .order_by(Proposal.created_at.desc())).first()  # type: ignore[attr-defined]


def seal_meeting(session: Session, meeting: Meeting, *, requested_by: str) -> Proposal:
    """Ask the office bearers to seal a closed meeting. A waiting seal with nobody's signature yet
    is replaced if anything it covers has changed (for example the notes were approved since)."""
    if meeting.status != CLOSED:
        fail("not_closed", "meeting_not_closed", 409)
    payload = seal_payload(session, meeting.group_id, meeting_summary(session, meeting))
    waiting = _seal_proposal(session, meeting)
    if waiting is not None and waiting.status in OPEN_STATUSES:
        if payload_of(waiting) == payload or signatures_of(session, waiting):
            return waiting
        cancel(session, waiting, "replaced")
    return create_proposal(session, meeting.group_id, "meeting_seal", payload, requested_by=requested_by,
                           meeting_id=meeting.id)


propose_seal = seal_meeting       # the name the registry's cut-off import uses


@executor("meeting_seal")
def _seal(session: Session, p: Proposal) -> dict[str, Any]:
    meeting = session.get(Meeting, p.meeting_id)
    if meeting is None or meeting.status != CLOSED:
        raise api_error("not_closed", "meeting_not_closed", 409)
    seal = store_seal(session, meeting.group_id, meeting.id, payload_of(p), p.id)
    meeting.status, meeting.sealed_at = SEALED, now()
    session.add(meeting)
    return {"seal_id": seal.id, "seq": seal.seq, "hash": seal.payload_hash}
