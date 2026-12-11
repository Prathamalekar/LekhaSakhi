"""Her turn: hear, read back, "haan". Nothing posts to the books before "haan".

    start_turn ──▶ active ──record_turn──▶ pending rows, read back ──confirm_turn ("haan")──▶ done
                     │                        └──correct_turn ("nahi", one field)──▶ new pending rows
                     └──another turn starts on the same device, or the meeting closes──▶ left

One active turn per device: starting the next member's turn leaves the last one, and whatever
it still had pending never counts. A member who is away may pay through another member who is
here; her attendance then says who brought it. After "haan", a mistake is fixed before the
seal by `correct_turn`: a correction proposal that two office bearers approve, which reverses
the entry and posts the right amounts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.phrases import Line, say
from ..core.time import now, today
from ..voice.readback import read_back
from ..ledger.engine import (CONFIRMED, CORRECTED, INTEREST, PENDING, PRINCIPAL, Balance, Entry, GroupRules,
                             Payment, RepaymentSplit, apply_confirmed, confirm, field_totals, normalise_payment, plan_entries,
                             split_repayment, unusual_reasons)
from ..ledger.models import JournalEntry, Posting
from ..ledger.positions import position_of
from ..ledger.postings import TURN, post, reverse, turn_lines
from ..models import Transaction
from ..registry.bylaws import bylaws_on, check_amount
from ..registry.models import Member
from .attendance import ACTIVE as MEMBER_ACTIVE, marks_of, note_paid_by
from .models import Meeting, Turn
from .states import OPEN, clean_text, require_open

ACTIVE, DONE, LEFT = "active", "done", "left"
FIELDS = ("savings", "repayment", "fine")


def device_of(person: Any) -> str:
    """The phone a request came from, or the browser of the person signed in."""
    return person.device_id or f"web:{person.id}"


def meeting_rules(session: Session, meeting: Meeting) -> GroupRules:
    """The bylaws in force on the meeting's own date."""
    rules = bylaws_on(session, meeting.group_id, meeting.date).rules
    return GroupRules(rules.compulsory_savings, rules.loan_interest_percent_per_month, rules.meetings_per_month)


def balance_now(session: Session, member: Member, meeting: Meeting | None = None) -> Balance:
    """Her savings and loan now; for a meeting, also what her loans' schedules say she owes at it
    (loans.repayment.owed_now), so a kisht pays overdue first, then interest, then principal."""
    position = position_of(session, member.group_id, member.id)
    owed = None
    if meeting is not None:
        from ..loans.repayment import owed_now

        rules = meeting_rules(session, meeting)
        owed = owed_now(session, member.group_id, member.id, meeting.date,
                        rate_percent=rules.interest_rate_percent_per_month,
                        meetings_per_month=rules.meetings_per_month)
    return Balance(position.savings_total, position.loan, owed)


def loans_changed(session: Session, member: Member, day: date) -> None:
    """Money moved on her loan account: close a loan now repaid (loans.repayment.refresh_status)."""
    from ..loans.repayment import refresh_status

    refresh_status(session, member.group_id, member.id, day)


def name_of(member: Member) -> tuple[str, str]:
    from ..voice.parse.names import person_from_row
    return person_from_row(member).name_devanagari, member.name_roman


def _member(session: Session, meeting: Meeting, member_id: str) -> Member:
    member = session.get(Member, member_id)
    if member is None or member.group_id != meeting.group_id:
        raise api_error("unknown_member", "attendance_unknown_member", 422)
    if member.status != MEMBER_ACTIVE:
        fail("member_not_active", "attendance_member_inactive", 409)
    return member


def get_turn(session: Session, turn_id: str) -> Turn:
    turn = session.get(Turn, turn_id)
    if turn is None:
        raise api_error("unknown_turn", "turn_unknown", 404)
    return turn


def active_turn(session: Session, device: str) -> Turn | None:
    return session.exec(select(Turn).where(Turn.device == device, Turn.status == ACTIVE)).first()


def turn_rows(session: Session, turn: Turn, status: str | None = None) -> list[Transaction]:
    query = select(Transaction).where(Transaction.turn_id == turn.id)
    if status is not None:
        query = query.where(Transaction.status == status)
    return list(session.exec(query.order_by(Transaction.id)).all())


def start_turn(session: Session, meeting: Meeting, member_id: str, *, device: str, started_by: str,
               paid_by: str | None = None, id: str | None = None) -> Turn:
    """Open her turn on this device. The same member's active turn is resumed; any other active
    turn on the device is left (what it had pending never counts)."""
    require_open(meeting)
    member = _member(session, meeting, member_id)
    marks = marks_of(session, meeting)
    if paid_by is not None:
        payer = _member(session, meeting, paid_by)
        if payer.id == member.id:
            fail("paid_by_self", "turn_paid_by_self", 422)
        if payer.id in marks and not marks[payer.id].present:
            fail("payer_absent", "turn_payer_absent", 409)
    elif member.id in marks and not marks[member.id].present:
        fail("not_present", "turn_member_absent", 409)
    current = active_turn(session, device)
    if current is not None:
        if (current.meeting_id, current.member_id, current.paid_by_member_id) == (meeting.id, member.id, paid_by):
            return current
        current.status, current.ended_at = LEFT, now()
        session.add(current)
        session.flush()
    if paid_by is not None:
        note_paid_by(session, meeting, member.id, paid_by, marked_by=started_by)
    turn = Turn(id=id or new_id(), meeting_id=meeting.id, member_id=member.id, device=device, paid_by_member_id=paid_by,
                started_by=started_by)
    session.add(turn)
    session.flush()
    return turn


@dataclass(frozen=True)
class Heard:
    """Where the amounts came from: the recogniser's words, never audio."""
    transcript: str | None = None
    alternatives: str | None = None       # JSON list of {text, confidence}
    confidence: float | None = None
    source: str = "browser"


def _add_rows(session: Session, entries: list[Entry], turn: Turn, heard: Heard) -> None:
    for e in entries:
        session.add(Transaction(meeting_id=turn.meeting_id, member_id=turn.member_id, type=e.type, amount=e.amount,
                                status=PENDING, turn_id=turn.id, transcript=heard.transcript,
                                alternatives=heard.alternatives, confidence=heard.confidence, source=heard.source))


def _require_active(session: Session, turn: Turn) -> tuple[Meeting, Member]:
    if turn.status != ACTIVE:
        fail("turn_not_active", "turn_not_active", 409)
    meeting = session.get(Meeting, turn.meeting_id)
    require_open(meeting)
    return meeting, session.get(Member, turn.member_id)


def record_turn(session: Session, turn: Turn, payment: Payment, heard: Heard = Heard()) -> list[str]:
    """Save what she said as pending rows (today's plan_entries). Returns the notes on amounts moved:
    a kisht above her loan plus interest is her bachat all the same."""
    meeting, member = _require_active(session, turn)
    for field in FIELDS:
        check_amount(session, meeting.group_id, getattr(payment, field), day=meeting.date, what=field)
    balance, rules = balance_now(session, member, meeting), meeting_rules(session, meeting)
    payment, moved = normalise_payment(payment, balance, rules)
    entries = plan_entries(payment, balance, rules, member_id=member.id)
    if not entries:
        fail("nothing_to_save", "turn_nothing", 422)
    # A new try replaces an unfinished one: the old rows stay, marked corrected.
    for old in session.exec(select(Transaction).where(Transaction.meeting_id == meeting.id,
                                                      Transaction.member_id == member.id,
                                                      Transaction.status == PENDING)).all():
        old.status = CORRECTED
        session.add(old)
    _add_rows(session, entries, turn, heard)
    session.flush()
    return moved


@dataclass(frozen=True)
class Readback:
    rows: list[Transaction]
    payment: Payment
    split: RepaymentSplit | None
    unusual: list[str]
    line: Line
    shortfall: Line | None


def readback(session: Session, turn: Turn) -> Readback:
    """Her pending amounts, how a kisht splits, what looks unusual, and the line read back to her."""
    rows = turn_rows(session, turn, PENDING)
    if not rows:
        fail("nothing_pending", "turn_nothing_pending", 409)
    meeting, member = session.get(Meeting, turn.meeting_id), session.get(Member, turn.member_id)
    payment = Payment(**field_totals([Entry(r.type, r.amount, r.status) for r in rows]))
    balance, rules = balance_now(session, member, meeting), meeting_rules(session, meeting)
    split = shortfall = None
    if payment.repayment:
        split = split_repayment(payment.repayment, balance.loan_principal, rules.interest_rate_percent_per_month,
                                rules.meetings_per_month, balance.owed)
        if split.shortfall:
            shortfall = say("interest_shortfall", amount=split.shortfall)
    line = read_back(name_of(member), payment.savings or None, payment.repayment or None, payment.fine or None)
    if turn.paid_by_member_id:
        payer = say("turn_paid_by", name=name_of(session.get(Member, turn.paid_by_member_id)))
        line = Line(f"{payer.speak} {line.speak}", f"{payer.show} {line.show}")
    return Readback(rows, payment, split, unusual_reasons(payment, balance, rules), line, shortfall)


def _answer(said: str | None) -> None:
    """The app may pass what she said; it must be a "haan"."""
    if said is None:
        return
    from ..voice.parse.intents import NO, YES, yes_no

    answer = yes_no(said)
    if answer == NO:
        fail("said_no", "turn_said_no", 409)
    if answer != YES:
        fail("say_again", "turn_say_again", 422)


def confirm_turn(session: Session, turn: Turn, *, said: str | None, confirmed_by: str) -> JournalEntry:
    """Her "haan": the pending rows become confirmed and post to the books, now and only now."""
    meeting, member = _require_active(session, turn)
    _answer(said)
    rows = turn_rows(session, turn, PENDING)
    if not rows:
        fail("nothing_pending", "turn_nothing_pending", 409)
    confirmed = confirm(Entry(r.type, r.amount, r.status, r.member_id) for r in rows)
    apply_confirmed(balance_now(session, member), confirmed)          # refuses a loan below zero
    entry = post(session, meeting.group_id, turn_lines(member.id, confirmed), key=f"turn:{rows[0].id}", kind=TURN,
                 created_by=confirmed_by, narration="Meeting turn", meeting_id=meeting.id, member_id=member.id)
    for r in rows:
        r.status, r.entry_id = CONFIRMED, entry.id
        session.add(r)
    if any(e.type in (INTEREST, PRINCIPAL) for e in confirmed):
        loans_changed(session, member, meeting.date)
    turn.status, turn.ended_at = DONE, now()
    session.add(turn)
    session.flush()
    from ..notify.service import queue_receipt            # her WhatsApp receipt, if she wants one

    queue_receipt(session, member, entry.id, by=confirmed_by)
    return entry


@dataclass(frozen=True)
class Correction:
    pending: bool                     # True: fixed before "haan", read it back again
    proposal: Proposal | None = None  # after "haan": the office bearers decide


def correct_turn(session: Session, turn: Turn, field: str, amount: int, *, reason: str = "",
                 requested_by: str) -> Correction:
    """Fix one amount. Before "haan" the field's pending rows are replaced (today's correct logic);
    after it, in the same open meeting, a correction proposal reverses the entry and posts the
    right amounts once two office bearers approve."""
    if field not in FIELDS:
        fail("unknown_field", "turn_unknown_field", 422)
    Payment(**{field: amount})                                        # whole rupees, or a refusal
    at = session.get(Meeting, turn.meeting_id)
    check_amount(session, at.group_id, amount, day=at.date, what=field)
    if turn.status == ACTIVE and turn_rows(session, turn, PENDING):
        meeting, member = _require_active(session, turn)
        rows = turn_rows(session, turn, PENDING)
        for r in rows:
            if Entry(r.type, r.amount).field == field:
                r.status = CORRECTED
                session.add(r)
        entries = plan_entries(Payment(**{field: amount}), balance_now(session, member, meeting), meeting_rules(session, meeting),
                               member_id=member.id)
        template = rows[0]
        _add_rows(session, entries, turn, Heard(template.transcript, template.alternatives, template.confidence,
                                                template.source))
        # She fixed the amount herself before "haan": the referee's reading of her first words no longer applies.
        turn.recheck = turn.recheck_heard = None
        session.add(turn)
        session.flush()
        return Correction(pending=True)
    if turn.status != DONE:
        fail("turn_not_active", "turn_not_active", 409)
    meeting = session.get(Meeting, turn.meeting_id)
    if meeting.status != OPEN:
        fail("correct_closed", "turn_correct_closed", 409)
    rows = turn_rows(session, turn, CONFIRMED)
    if not rows:
        fail("nothing_confirmed", "turn_nothing_confirmed", 409)
    said = field_totals([Entry(r.type, r.amount, r.status) for r in rows])
    replacement = {**said, field: amount}
    if replacement == said:
        fail("correct_same", "turn_correct_same", 422)
    clean = clean_text(reason)
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    entry = session.get(JournalEntry, rows[0].entry_id)
    return Correction(pending=False, proposal=create_proposal(
        session, meeting.group_id, "correction",
        {"entry_id": entry.id, "entry_seq": entry.seq, "amount": sum(said.values()), "reason": clean,
         "turn_id": turn.id, "replacement": replacement},
        requested_by=requested_by, meeting_id=meeting.id, for_member_id=turn.member_id))


def end_turns(session: Session, meeting: Meeting) -> None:
    """The meeting is closing: turns still active are left, and their pending rows never count."""
    for turn in session.exec(select(Turn).where(Turn.meeting_id == meeting.id, Turn.status == ACTIVE)).all():
        turn.status, turn.ended_at = LEFT, now()
        session.add(turn)
    session.flush()


# ---- Corrections through the books (proposal kind "correction") -------------------------------

def propose_correction(session: Session, group_id: str, entry_id: str, reason: str, *, requested_by: str) -> Proposal:
    """A real mistake is fixed by reversing its entry, in an open meeting, with two office bearers."""
    from .lifecycle import current_meeting

    entry = session.get(JournalEntry, entry_id)
    if entry is None or entry.group_id != group_id:
        raise api_error("unknown_entry", "ledger_unknown_entry", 404)
    if entry.kind in ("reversal", "opening"):
        fail("cannot_reverse", "ledger_cannot_reverse", 409)
    clean = clean_text(reason)
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    meeting = current_meeting(session, group_id)
    amount = sum(p.debit for p in session.exec(select(Posting).where(Posting.entry_id == entry.id)).all())
    return create_proposal(session, group_id, "correction",
                           {"entry_id": entry.id, "entry_seq": entry.seq, "amount": amount, "reason": clean},
                           requested_by=requested_by, meeting_id=meeting.id if meeting else None,
                           for_member_id=entry.member_id)


@executor("correction")
def _correct(session: Session, p: Proposal) -> dict[str, Any]:
    """Reverse the entry; its rows become "corrected". With a replacement (correct_turn), post the
    right amounts as her turn again, split with her balance after the reversal."""
    data = payload_of(p)
    undo = reverse(session, data["entry_id"], reason=data["reason"], created_by=p.requested_by, proposal_id=p.id)
    rows = session.exec(select(Transaction).where(Transaction.entry_id == data["entry_id"])).all()
    for row in rows:
        row.status = CORRECTED
        session.add(row)
    result: dict[str, Any] = {"reversal_id": undo.id, "rows": [r.id for r in rows]}
    replacement = data.get("replacement")
    member = session.get(Member, p.for_member_id) if p.for_member_id else None
    if replacement and any(replacement.values()):
        meeting = session.get(Meeting, p.meeting_id)
        balance, rules = balance_now(session, member, meeting), meeting_rules(session, meeting)
        payment, _ = normalise_payment(Payment(**replacement), balance, rules)
        entries = confirm(plan_entries(payment, balance, rules, member_id=member.id))
        apply_confirmed(balance, entries)
        entry = post(session, p.group_id, turn_lines(member.id, entries), key=f"proposal:{p.id}", kind=TURN,
                     created_by=p.requested_by, narration="Corrected turn", meeting_id=meeting.id,
                     member_id=member.id, proposal_id=p.id)
        for e in entries:
            session.add(Transaction(meeting_id=meeting.id, member_id=member.id, type=e.type, amount=e.amount,
                                    status=CONFIRMED, entry_id=entry.id, turn_id=data.get("turn_id"),
                                    source="correction"))
        result["entry_id"] = entry.id
    if member is not None:
        loans_changed(session, member, today())
    session.flush()
    return result


def describe_correction(session: Session, p: Proposal, name: tuple[str, str]) -> Line:
    data = payload_of(p)
    reason = Line(data.get("reason", ""), data.get("reason", ""))
    if data.get("replacement"):
        return say("proposal_correction_to", name=name, amount=data["amount"], new=sum(data["replacement"].values()),
                   reason=reason)
    return say("proposal_correction", name=name, amount=data["amount"], reason=reason)


def alternatives_json(alternatives: list[dict]) -> str:
    return json.dumps(alternatives, ensure_ascii=False)
