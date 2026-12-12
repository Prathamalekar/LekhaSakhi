"""The server referee: a synced turn's words, read again by the server's own parser.

A phone understands her words offline with its own parser and reads the amounts back; she says
"haan" to what she heard. When the turn syncs (`turn.recorded`), the server reads the same
words (the transcript and the recogniser's alternatives) with the Python parser, the same way
`POST /api/understand` does, and compares.

- They agree, or the amounts were typed (keypad), or there are no words: nothing is marked.
- They differ: the turn is marked `amounts_differ`. The server could not read the words as
  amounts at all: `not_understood`. Either way the phone's amounts stand, because her "haan"
  was to them. The mark reaches the bookkeeper and the office bearers through the change feed
  and `GET /api/rechecks`; one of them listens to her or checks the paper, then clears it with
  a note (and asks for a correction if the money was wrong).

A total with no split ("paanch sau") is compared as a total: the phone asked her how it splits.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.time import now
from ..ledger.engine import Payment, normalise_payment
from ..registry.members import variants_by_member
from ..registry.models import Member
from ..voice.parse.amounts import ONLY_TOTAL, Alternative, AmountsResult, parse_best
from ..voice.parse.names import person_from_row
from .models import Meeting, Turn
from .turns import DONE, balance_now, meeting_rules

AMOUNTS_DIFFER, NOT_UNDERSTOOD = "amounts_differ", "not_understood"
KEYPAD = "keypad"


@dataclass(frozen=True)
class Verdict:
    reason: str | None              # None: the server agrees
    heard: dict


def _aliases(session: Session, group_id: str) -> list[list[str]]:
    variants = variants_by_member(session, group_id)
    out = []
    for m in session.exec(select(Member).where(Member.group_id == group_id)).all():
        person = person_from_row(m, variants.get(m.id, ()))
        out.append([person.name_devanagari, m.name_roman, *person.aliases])
    return out


def _heard(r: AmountsResult) -> dict:
    return {"result": r.kind, "savings": r.savings, "repayment": r.repayment, "fine": r.fine,
            "voluntary": r.voluntary, "total": r.total, "warnings": list(r.warnings)}


def judge(session: Session, turn: Turn, recorded: Payment, alternatives: list[Alternative]) -> Verdict:
    """The server's reading of her words against the amounts the phone recorded (after the
    phone's amounts went through record_turn, so both sides are normalised the same way)."""
    meeting = session.get(Meeting, turn.meeting_id)
    member = session.get(Member, turn.member_id)
    r = parse_best(alternatives, members=_aliases(session, meeting.group_id))
    heard = _heard(r)
    if r.kind == ONLY_TOTAL and r.total is not None:
        return Verdict(None if r.total == recorded.total else AMOUNTS_DIFFER, heard)
    if not any(x is not None for x in (r.savings, r.repayment, r.fine, r.voluntary)):
        return Verdict(NOT_UNDERSTOOD, heard)
    said = Payment(savings=(r.savings or 0) + (r.voluntary or 0), repayment=r.repayment or 0, fine=r.fine or 0)
    server, _ = normalise_payment(said, balance_now(session, member, meeting), meeting_rules(session, meeting))
    same = (server.savings, server.repayment, server.fine) == (recorded.savings, recorded.repayment, recorded.fine)
    return Verdict(None if same else AMOUNTS_DIFFER, heard)


def referee_turn(session: Session, turn: Turn, recorded: Payment, *, transcript: str | None,
                 alternatives: list[Alternative], source: str) -> str | None:
    """Mark (or unmark, when she was recorded again) the turn. Returns the mark, or None."""
    if not alternatives and transcript and transcript.strip():
        alternatives = [Alternative(transcript)]
    verdict = Verdict(None, {}) if source == KEYPAD or not alternatives else \
        judge(session, turn, recorded, alternatives)
    turn.recheck = verdict.reason
    turn.recheck_heard = json.dumps(verdict.heard, ensure_ascii=False, sort_keys=True) if verdict.reason else None
    turn.recheck_cleared_by = turn.recheck_cleared_at = turn.recheck_note = None
    session.add(turn)
    session.flush()
    return verdict.reason


def open_rechecks(session: Session, group_id: str) -> list[Turn]:
    """Confirmed turns the referee marked and nobody has cleared yet, oldest first."""
    return list(session.exec(
        select(Turn).join(Meeting, Meeting.id == Turn.meeting_id)
        .where(Meeting.group_id == group_id, Turn.status == DONE, Turn.recheck.is_not(None),  # type: ignore[union-attr]
               Turn.recheck_cleared_at.is_(None))                                          # type: ignore[union-attr]
        .order_by(Turn.started_at)).all())


def clear_recheck(session: Session, turn: Turn, *, cleared_by: str, note: str) -> Turn:
    """Someone listened to her or checked the paper. The note says what they found."""
    if turn.recheck is None or turn.recheck_cleared_at is not None:
        fail("recheck_none", "recheck_none", 409)
    clean = " ".join(note.split())
    if not clean:
        fail("recheck_note_needed", "recheck_note_needed", 422)
    turn.recheck_cleared_by, turn.recheck_cleared_at, turn.recheck_note = cleared_by, now(), clean[:500]
    session.add(turn)
    session.flush()
    return turn
