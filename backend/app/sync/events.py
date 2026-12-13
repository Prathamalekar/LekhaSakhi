"""Appendix B: each event type, its body, its online twin and the service function it calls.

`apply_event` runs one event the way its online route would: the twin route's access rule
(routes.access.RULES), then the same service function with the same arguments. The differences:
the group and meeting come from the envelope, the phone's ids are kept (a meeting, turn, row,
request or utterance id in the body; a proposal made by the event takes the event's id), and
the turn's device is the phone that sent it.

Confidence values in a body are integers in thousandths (0-1000), because signed JSON carries no
floats.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date as Date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from ..approvals.models import Proposal
from ..bank.models import BankTransaction
from ..core.errors import api_error, fail
from ..core.ids import is_id
from ..core.phrases import Line
from ..core.settings import Settings
from ..identity import Person
from ..loans.models import LoanRequest
from ..meetings.models import GroupTransaction, Turn
from ..meetings.schemas import MarkIn, Reason, Said
from ..models import Meeting, Utterance
from ..schemas import CashRupees, NoteCount, Rupees, Source, UtteranceKind
from .envelope import Envelope

Id = Annotated[str, Field(min_length=26, max_length=26)]
Milli = Annotated[int, Field(ge=0, le=1000, strict=True)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MeetingStarted(Body):
    meeting_id: Id
    date: Date


class OpenedWithReason(Body):
    reason: Annotated[str, Field(min_length=1, max_length=500)]


class AttendanceMarked(Body):
    marks: list[MarkIn] = Field(min_length=1, max_length=200)


class TurnStarted(Body):
    turn_id: Id
    member_id: Id
    paid_by_member_id: Id | None = None


class Alternative(Body):
    text: Annotated[str, Field(max_length=500)]
    confidence: Milli = 0


class TurnRecorded(Body):
    turn_id: Id
    savings: Rupees = 0
    repayment: Rupees = 0
    fine: Rupees = 0
    transcript: Annotated[str, Field(max_length=1000)] | None = None
    alternatives: list[Alternative] = Field(default=[], max_length=10)
    confidence: Milli | None = None
    source: Source = "keypad"


class TurnConfirmed(Body):
    turn_id: Id
    said: Said | None = None


class TurnCorrected(Body):
    turn_id: Id
    field: Literal["savings", "repayment", "fine"]
    amount: Rupees
    reason: Reason = ""


class GroupTransactionAdded(Body):
    row_id: Id
    kind: Literal["bank_deposit", "bank_withdrawal", "vo_repayment", "expense", "grant", "other_receipt"]
    amount: CashRupees
    interest: CashRupees = 0
    mode: Literal["cash", "bank", "online"] = "cash"
    institution: Literal["", "VO", "CLF", "SRLM", "Bank", "Others"] = ""
    reference: Annotated[str, Field(max_length=40)] = ""
    purpose: Annotated[str, Field(max_length=200)] = ""


class RowAnswered(Body):
    row_id: Id
    said: Said


class BankTransactionRecorded(Body):
    row_id: Id
    account_id: Id
    kind: Annotated[str, Field(max_length=30)]
    amount: int = Field(strict=True, gt=0)
    value_date: Date | None = None
    mode: Annotated[str, Field(max_length=20)] = "cash"
    reference: Annotated[str, Field(max_length=40)] = ""
    cheque_no: Annotated[str, Field(max_length=20)] = ""
    to_account_id: Id | None = None


class LoanRequestMade(Body):
    request_id: Id
    member_id: Id
    amount: int = Field(strict=True, gt=0)
    purpose: Annotated[str, Field(max_length=200)]
    period_months: int = Field(strict=True, gt=0)
    category: Annotated[str, Field(max_length=30)] = "income"
    valid_until: Date | None = None
    utterance: Annotated[str, Field(max_length=500)] = ""


class RequestAnswered(Body):
    request_id: Id
    said: Said


class RequestDecided(Body):
    request_id: Id
    decision: Literal["approved", "declined"]
    yes: int = Field(strict=True, ge=0)
    no: int = Field(strict=True, ge=0)
    abstain: int = Field(default=0, strict=True, ge=0)


class DisbursementRequested(Body):
    request_id: Id
    fund_source: Annotated[str, Field(max_length=30)] = "group_fund"
    paid_from: Annotated[str, Field(max_length=30)] = "cash"


class WithdrawalRequested(Body):
    member_id: Id
    amount: int = Field(strict=True, gt=0)
    savings_type: Annotated[str, Field(max_length=40)] = "compulsory"


class ProposalConsented(Body):
    subject_event_id: Id | None = None     # the event that made the proposal: its id is the proposal's
    proposal_id: Id | None = None
    said: Annotated[str, Field(min_length=1, max_length=200)]


class CashCounted(Body):
    counted: CashRupees | None = None
    notes: dict[Literal["500", "200", "100", "50", "20", "10", "coins"], NoteCount] | None = None
    reason: Annotated[str, Field(max_length=500)] = ""


class Nothing(Body):
    pass


class UtteranceRecorded(Body):
    utterance_id: Id
    kind: UtteranceKind = "discussion"
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    member_id: Id | None = None
    alternatives: list[Alternative] = Field(default=[], max_length=10)
    confidence: Milli | None = None
    source: Source = "keypad"


@dataclass
class Context:
    """What an event runs with: the request's session and person, the phone, today and the settings."""
    session: Session
    person: Person
    envelope: Envelope
    today: Date
    settings: Settings
    meeting: Meeting | None = None          # the meeting it writes in, once found


Apply = Callable[[Context, Any], dict[str, Any]]
Where = Callable[[Context, Any], Meeting | None]
Params = Callable[[Context, Any], dict[str, str]]


@dataclass(frozen=True)
class Kind:
    body: type[Body]
    twin: str                       # the online route's rule key (routes.access.RULES)
    apply: Apply
    where: Where                    # the meeting this event writes in, or None
    params: Params                  # the twin route's path parameters
    new_ids: tuple[tuple[str, type], ...] = ()  # (body field, or "@event" for the event's id; table)
    locked: bool = True             # only the phone that started the meeting may send it


def _line(line: Line) -> dict[str, str]:
    return {"speak": line.speak, "show": line.show}


def _milli(value: int | None) -> float | None:
    return None if value is None else value / 1000


def _alternatives(items: list[Alternative]) -> list[dict[str, Any]]:
    return [{"text": a.text, "confidence": a.confidence / 1000} for a in items]


# ---- Where an event writes, checked against the envelope ---------------------------------------

def _meeting_of_envelope(ctx: Context, _body: Any) -> Meeting | None:
    if ctx.envelope.meeting_id is None:
        fail("needs_meeting", "approval_needs_meeting", 409)
    return _meeting(ctx, ctx.envelope.meeting_id)


def _optional_meeting(ctx: Context, _body: Any) -> Meeting | None:
    return _meeting(ctx, ctx.envelope.meeting_id) if ctx.envelope.meeting_id else None


def _meeting(ctx: Context, meeting_id: str | None) -> Meeting | None:
    if meeting_id is None:
        return None
    meeting = ctx.session.get(Meeting, meeting_id)
    if meeting is None or meeting.group_id != ctx.envelope.group_id:
        raise api_error("unknown_meeting", "sync_meeting_unknown", 404)
    return meeting


def _of_record(getter: Callable[[Session, str], Any], field: str) -> Where:
    """The meeting of the record the body names (a turn, a row)."""
    def where(ctx: Context, body: Any) -> Meeting | None:
        row = getter(ctx.session, getattr(body, field))
        group_id = getattr(row, "group_id", None)
        meeting = _meeting(ctx, row.meeting_id)
        if (group_id or (meeting.group_id if meeting else None)) != ctx.envelope.group_id:
            fail("wrong_group", "sync_wrong_group", 409)
        return meeting
    return where


def _new_meeting(ctx: Context, body: MeetingStarted) -> Meeting | None:
    if ctx.envelope.meeting_id != body.meeting_id:
        fail("meeting_mismatch", "sync_meeting_mismatch", 409)
    return None


def _proposal_meeting(ctx: Context, body: ProposalConsented) -> Meeting | None:
    from ..approvals.proposals import get_proposal

    p = get_proposal(ctx.session, _proposal_id(body))
    if p.group_id != ctx.envelope.group_id:
        fail("wrong_group", "sync_wrong_group", 409)
    return _meeting(ctx, p.meeting_id)


def _proposal_id(body: ProposalConsented) -> str:
    chosen = {i for i in (body.subject_event_id, body.proposal_id) if i}
    if len(chosen) != 1:
        fail("bad_body", "sync_bad_body", 422)
    return chosen.pop()


def _none(_ctx: Context, _body: Any) -> dict[str, str]:
    return {}


def _meeting_param(ctx: Context, _body: Any) -> dict[str, str]:
    return {"meeting_id": ctx.envelope.meeting_id or ""}


def _param(name: str, field: str | None = None) -> Params:
    return lambda _ctx, body: {name: getattr(body, field or name)}


# ---- The service calls -------------------------------------------------------------------------

def _meeting_started(ctx: Context, body: MeetingStarted) -> dict[str, Any]:
    from ..meetings.lifecycle import open_meeting, proposal_for

    if body.date > ctx.today:
        fail("meeting_future", "meeting_future", 422)
    meeting, resumed = open_meeting(ctx.session, ctx.envelope.group_id, body.date, requested_by=ctx.person.id,
                                    today=ctx.today, device_id=ctx.envelope.device_id, id=body.meeting_id,
                                    open_signatures=ctx.settings.meeting_open_signatures)
    if resumed and meeting.id != body.meeting_id:
        fail("meeting_in_progress", "sync_meeting_in_progress", 409)
    opening = proposal_for(ctx.session, meeting, "meeting_open")
    return {"meeting_id": meeting.id, "number": meeting.number, "status": meeting.status,
            "opening_proposal_id": opening.id if opening else None,
            "proposal_id": opening.id if opening else None}       # what an offline signature finds


def _opened_with_reason(ctx: Context, body: OpenedWithReason) -> dict[str, Any]:
    from ..core.audit import audit
    from ..meetings.lifecycle import confirm_opening

    meeting = confirm_opening(ctx.session, ctx.meeting, reason=body.reason)
    audit(ctx.session, "meeting_opened_by_two", ctx.person.id, meeting.id, {"reason": meeting.opening_reason})
    return {"meeting_id": meeting.id, "status": meeting.status, "verified": meeting.verified}


def _attendance_marked(ctx: Context, body: AttendanceMarked) -> dict[str, Any]:
    from ..identity.roles import require
    from ..meetings.attendance import Mark, mark_attendance

    require(ctx.session, ctx.person, "run_meeting", ctx.meeting.group_id)
    rows = mark_attendance(ctx.session, ctx.meeting, [Mark(m.member_id, m.present, m.late, m.reason)
                                                      for m in body.marks], marked_by=ctx.person.id)
    return {"marked": len(rows)}


def _turn_started(ctx: Context, body: TurnStarted) -> dict[str, Any]:
    from ..meetings.turns import start_turn

    turn = start_turn(ctx.session, ctx.meeting, body.member_id, device=ctx.envelope.device_id,
                      started_by=ctx.person.id, paid_by=body.paid_by_member_id, id=body.turn_id)
    if turn.id != body.turn_id:
        fail("turn_in_progress", "sync_turn_in_progress", 409)
    return {"turn_id": turn.id}


def _turn_recorded(ctx: Context, body: TurnRecorded) -> dict[str, Any]:
    from ..ledger.engine import Payment
    from ..meetings.referee import referee_turn
    from ..meetings.turns import Heard, alternatives_json, get_turn, readback, record_turn
    from ..routes.common import log_event
    from ..voice.parse.amounts import Alternative as ParsedAlternative

    turn = get_turn(ctx.session, body.turn_id)
    heard = Heard(body.transcript, alternatives_json(_alternatives(body.alternatives)), _milli(body.confidence),
                  body.source)
    moved = record_turn(ctx.session, turn, Payment(savings=body.savings, repayment=body.repayment, fine=body.fine),
                        heard)
    rb = readback(ctx.session, turn)
    log_event(ctx.session, "read_back", turn.meeting_id, turn.member_id, savings=rb.payment.savings,
              repayment=rb.payment.repayment, fine=rb.payment.fine, unusual=moved + rb.unusual, source=body.source)
    # The server referee: her words read again by the server's parser. The phone's amounts stand.
    recheck = referee_turn(ctx.session, turn, rb.payment, transcript=body.transcript, source=body.source,
                           alternatives=[ParsedAlternative(a.text, a.confidence / 1000) for a in body.alternatives])
    return {"turn_id": turn.id, "unusual": moved + rb.unusual, "recheck": recheck,
            "lines": {"read_back": _line(rb.line)}}


def _turn_confirmed(ctx: Context, body: TurnConfirmed) -> dict[str, Any]:
    from ..meetings.turns import confirm_turn, get_turn

    entry = confirm_turn(ctx.session, get_turn(ctx.session, body.turn_id), said=body.said, confirmed_by=ctx.person.id)
    return {"turn_id": body.turn_id, "entry_id": entry.id}


def _turn_corrected(ctx: Context, body: TurnCorrected) -> dict[str, Any]:
    from ..core.audit import audit
    from ..meetings.turns import correct_turn, get_turn
    from ..routes.common import log_event

    turn = get_turn(ctx.session, body.turn_id)
    result = correct_turn(ctx.session, turn, body.field, body.amount, reason=body.reason, requested_by=ctx.person.id)
    log_event(ctx.session, "corrected", turn.meeting_id, turn.member_id, field=body.field,
              after_haan=not result.pending)
    if result.pending:
        return {"turn_id": turn.id, "pending": True}
    audit(ctx.session, "turn_correction_proposed", ctx.person.id, turn.id, {"proposal_id": result.proposal.id})
    return {"turn_id": turn.id, "pending": False, "proposal_id": result.proposal.id}


def _group_transaction_added(ctx: Context, body: GroupTransactionAdded) -> dict[str, Any]:
    from ..identity.roles import require
    from ..meetings import group_transactions as gtx

    require(ctx.session, ctx.person, "run_meeting", ctx.meeting.group_id)
    row = gtx.add_group_transaction(ctx.session, ctx.meeting, body.kind, amount=body.amount, interest=body.interest,
                                    mode=body.mode, institution=body.institution, reference=body.reference,
                                    purpose=body.purpose, created_by=ctx.person.id, id=body.row_id)
    return {"row_id": row.id, "lines": {"read_back": _line(gtx.read_back(row))}}


def _group_transaction_answered(ctx: Context, body: RowAnswered) -> dict[str, Any]:
    from ..core.audit import audit
    from ..identity.roles import require
    from ..meetings import group_transactions as gtx

    row = gtx.get_group_transaction(ctx.session, body.row_id)
    require(ctx.session, ctx.person, "run_meeting", row.group_id)
    row = gtx.confirm_group_transaction(ctx.session, row, said=body.said, confirmed_by=ctx.person.id)
    audit(ctx.session, "group_transaction", ctx.person.id, row.id, {"kind": row.kind, "status": row.status})
    return {"row_id": row.id, "status": gtx.status_of(ctx.session, row), "entry_id": row.entry_id,
            "proposal_id": row.proposal_id}


def _bank_transaction_recorded(ctx: Context, body: BankTransactionRecorded) -> dict[str, Any]:
    from ..bank.transactions import read_back, record_bank_transaction
    from ..identity.roles import require

    require(ctx.session, ctx.person, "run_meeting", ctx.envelope.group_id)
    row = record_bank_transaction(ctx.session, ctx.envelope.group_id, body.account_id, body.kind, amount=body.amount,
                                  value_date=body.value_date or ctx.today, today=ctx.today, created_by=ctx.person.id,
                                  mode=body.mode, reference=body.reference, cheque_no=body.cheque_no,
                                  to_account_id=body.to_account_id, meeting=ctx.meeting, id=body.row_id)
    return {"row_id": row.id, "lines": {"read_back": _line(read_back(ctx.session, row))}}


def _bank_transaction_answered(ctx: Context, body: RowAnswered) -> dict[str, Any]:
    from ..bank.transactions import confirm_bank_transaction, get_bank_transaction, status_of
    from ..identity.roles import require

    require(ctx.session, ctx.person, "run_meeting", ctx.envelope.group_id)
    row = confirm_bank_transaction(ctx.session, get_bank_transaction(ctx.session, body.row_id), said=body.said,
                                   confirmed_by=ctx.person.id)
    return {"row_id": row.id, "status": status_of(ctx.session, row), "proposal_id": row.proposal_id}


def _loan_request_made(ctx: Context, body: LoanRequestMade) -> dict[str, Any]:
    from ..loans.requests import read_back, request_loan

    row = request_loan(ctx.session, ctx.envelope.group_id, body.member_id, amount=body.amount, purpose=body.purpose,
                       period_months=body.period_months, category=body.category, valid_until=body.valid_until,
                       utterance=body.utterance, requested_by=ctx.person.id, today=ctx.today, id=body.request_id)
    return {"request_id": row.id, "status": row.status, "lines": {"read_back": _line(read_back(ctx.session, row))}}


def _request_in_group(ctx: Context, request_id: str):
    from ..loans.requests import get_request

    row = get_request(ctx.session, request_id)
    if row.group_id != ctx.envelope.group_id:
        fail("unknown_loan", "loan_unknown", 404)
    return row


def _loan_request_answered(ctx: Context, body: RequestAnswered) -> dict[str, Any]:
    from ..loans.requests import confirm_request

    row = confirm_request(ctx.session, _request_in_group(ctx, body.request_id), said=body.said)
    return {"request_id": row.id, "status": row.status}


def _loan_request_decided(ctx: Context, body: RequestDecided) -> dict[str, Any]:
    from ..loans.requests import record_group_decision

    _request_in_group(ctx, body.request_id)
    row, line = record_group_decision(ctx.session, body.request_id, decision=body.decision, yes=body.yes, no=body.no,
                                      abstain=body.abstain, meeting=ctx.meeting, today=ctx.today)
    return {"request_id": row.id, "status": row.status, "lines": {"decision": _line(line)}}


def _disbursement_requested(ctx: Context, body: DisbursementRequested) -> dict[str, Any]:
    from ..loans.disburse import propose_disbursement

    _request_in_group(ctx, body.request_id)
    p = propose_disbursement(ctx.session, body.request_id, fund_source=body.fund_source, paid_from=body.paid_from,
                             requested_by=ctx.person.id, meeting_id=ctx.meeting.id, today=ctx.today,
                             id=ctx.envelope.id)
    return {"proposal_id": p.id, "status": p.status}


def _withdrawal_requested(ctx: Context, body: WithdrawalRequested) -> dict[str, Any]:
    from ..core.audit import audit
    from ..ledger.fund_actions import propose_withdrawal
    from ..models import Member

    member = ctx.session.get(Member, body.member_id)
    if member is None or member.group_id != ctx.meeting.group_id:
        raise api_error("unknown_member", "ledger_unknown_member", 404)
    p = propose_withdrawal(ctx.session, ctx.meeting.group_id, member.id, body.amount, body.savings_type,
                           meeting_id=ctx.meeting.id, requested_by=ctx.person.id, id=ctx.envelope.id)
    audit(ctx.session, "withdrawal_proposed", ctx.person.id, p.id, {"savings_type": body.savings_type})
    return {"proposal_id": p.id, "status": p.status}


def _proposal_consented(ctx: Context, body: ProposalConsented) -> dict[str, Any]:
    from ..approvals.proposals import get_proposal, give_consent

    p = give_consent(ctx.session, get_proposal(ctx.session, _proposal_id(body)), body.said)
    return {"proposal_id": p.id, "status": p.status}


def _cash_counted(ctx: Context, body: CashCounted) -> dict[str, Any]:
    from ..meetings.cash_check import count_cash
    from ..routes.common import log_event

    result = count_cash(ctx.session, ctx.meeting, counted=body.counted, notes=body.notes, reason=body.reason)
    log_event(ctx.session, "cash_counted", ctx.meeting.id, None, expected=result.expected, counted=result.counted,
              difference=result.difference, explained=result.explained, closed=result.closed)
    return {"matches": result.matches, "expected": result.expected, "counted": result.counted,
            "difference": result.difference, "explained": result.explained, "closed": result.closed,
            "waiting_proposals": result.waiting}


def _meeting_closed(ctx: Context, _body: Nothing) -> dict[str, Any]:
    from ..identity.roles import require
    from ..meetings.lifecycle import close_meeting

    require(ctx.session, ctx.person, "run_meeting", ctx.meeting.group_id)
    meeting = close_meeting(ctx.session, ctx.meeting)
    return {"meeting_id": meeting.id, "status": meeting.status, "closing_cash": meeting.closing_cash,
            "closing_bank": meeting.closing_bank}


def _seal_requested(ctx: Context, _body: Nothing) -> dict[str, Any]:
    from ..meetings.seal import seal_meeting

    p = seal_meeting(ctx.session, ctx.meeting, requested_by=ctx.person.id)
    return {"proposal_id": p.id, "status": p.status}


def _utterance_recorded(ctx: Context, body: UtteranceRecorded) -> dict[str, Any]:
    from ..meetings.states import require_open
    from ..models import Member
    from ..routes.utterances import add_utterance

    if body.kind != "closing_question":
        require_open(ctx.meeting)
    if body.member_id is not None:
        member = ctx.session.get(Member, body.member_id)
        if member is None or member.group_id != ctx.meeting.group_id:
            fail("unknown_member", "ledger_unknown_member", 404)
    row = add_utterance(ctx.session, ctx.meeting.id, body.kind, body.text, body.member_id,
                        _alternatives(body.alternatives), _milli(body.confidence), body.source, id=body.utterance_id)
    return {"utterance_id": row.id, "seq": row.seq}


class OfflineSignature(Body):
    """One office bearer's fingerprint, made on her phone offline and carried to the group phone by QR."""
    subject_event_id: Id                    # the request event that made the proposal: she signed its hash
    person_id: Id
    decision: Literal["approve", "reject"] = "approve"
    reason: Annotated[str, Field(max_length=500)] = ""
    nonce: Annotated[str, Field(min_length=22, max_length=24)]     # 16 bytes from the group phone, base64url
    issued_at: Annotated[str, Field(max_length=40)]                # when it was asked, ISO 8601 with offset
    credential: dict[str, Any]              # her phone's WebAuthn assertion, as JSON


def event_proposal(session: Session, event_id: str) -> tuple[str, str] | None:
    """The hash of an accepted event and the proposal it made, or None (for "Hisaab jaanchiye" too)."""
    import json

    from .models import ACCEPTED, DeviceEvent

    row = session.get(DeviceEvent, event_id)
    if row is None or row.status != ACCEPTED:
        return None
    proposal_id = (json.loads(row.result).get("result") or {}).get("proposal_id")
    return (row.hash, proposal_id) if proposal_id else None


def _subject(ctx: Context, body: OfflineSignature) -> tuple[str, str]:
    """(the request event's hash, the proposal it made), from an event of this group already applied."""
    from .models import DeviceEvent

    row = ctx.session.get(DeviceEvent, body.subject_event_id)
    found = event_proposal(ctx.session, row.id) if row is not None and row.group_id == ctx.envelope.group_id \
        else None
    if found is None:
        raise api_error("subject_unknown", "offline_sign_subject_unknown", 409)
    return found


def _signature_meeting(ctx: Context, body: OfflineSignature) -> Meeting | None:
    from ..approvals.proposals import get_proposal

    p = get_proposal(ctx.session, _subject(ctx, body)[1])
    if p.group_id != ctx.envelope.group_id:
        fail("wrong_group", "sync_wrong_group", 409)
    return _meeting(ctx, p.meeting_id)


def _offline_signature(ctx: Context, body: OfflineSignature) -> dict[str, Any]:
    from ..approvals.proposals import add_offline_signature
    from ..core.time import now

    subject_hash, proposal_id = _subject(ctx, body)
    p = add_offline_signature(ctx.session, proposal_id, body.credential, ctx.settings, person_id=body.person_id,
                              subject_event_id=body.subject_event_id, subject_hash=subject_hash, nonce=body.nonce,
                              issued_at=body.issued_at, received_at=now(), decision=body.decision, reason=body.reason)
    return {"proposal_id": p.id, "status": p.status, "person_id": body.person_id, "decision": body.decision}


def _turn_getter(session: Session, turn_id: str):
    from ..meetings.turns import get_turn
    return get_turn(session, turn_id)


def _group_row_getter(session: Session, row_id: str):
    from ..meetings.group_transactions import get_group_transaction
    return get_group_transaction(session, row_id)


def _bank_row_getter(session: Session, row_id: str):
    from ..bank.transactions import get_bank_transaction
    return get_bank_transaction(session, row_id)


_turn = _of_record(_turn_getter, "turn_id")

KINDS: dict[str, Kind] = {
    "meeting.started": Kind(MeetingStarted, "POST /meetings", _meeting_started, _new_meeting, _none,
                            new_ids=(("meeting_id", Meeting),)),
    "meeting.opened_with_reason": Kind(OpenedWithReason, "POST /meetings/{meeting_id}/open-with-reason",
                                       _opened_with_reason, _meeting_of_envelope, _meeting_param),
    "attendance.marked": Kind(AttendanceMarked, "POST /meetings/{meeting_id}/attendance/marks", _attendance_marked,
                              _meeting_of_envelope, _meeting_param),
    "turn.started": Kind(TurnStarted, "POST /meetings/{meeting_id}/turns", _turn_started, _meeting_of_envelope,
                         _meeting_param, new_ids=(("turn_id", Turn),)),
    "turn.recorded": Kind(TurnRecorded, "POST /turns/{turn_id}/record", _turn_recorded, _turn, _param("turn_id")),
    "turn.confirmed": Kind(TurnConfirmed, "POST /turns/{turn_id}/confirm", _turn_confirmed, _turn,
                           _param("turn_id")),
    "turn.corrected": Kind(TurnCorrected, "POST /turns/{turn_id}/correct", _turn_corrected, _turn,
                           _param("turn_id")),
    "group_transaction.added": Kind(GroupTransactionAdded, "POST /meetings/{meeting_id}/group-transactions",
                                    _group_transaction_added, _meeting_of_envelope, _meeting_param,
                                    new_ids=(("row_id", GroupTransaction),)),
    "group_transaction.answered": Kind(RowAnswered, "POST /group-transactions/{row_id}/confirm",
                                       _group_transaction_answered, _of_record(_group_row_getter, "row_id"),
                                       _param("row_id")),
    "bank_transaction.recorded": Kind(BankTransactionRecorded, "POST /bank/transactions", _bank_transaction_recorded,
                                      _optional_meeting, _none, new_ids=(("row_id", BankTransaction),)),
    "bank_transaction.answered": Kind(RowAnswered, "POST /bank/transactions/{row_id}/answer",
                                      _bank_transaction_answered, _of_record(_bank_row_getter, "row_id"),
                                      _param("row_id")),
    "loan_request.made": Kind(LoanRequestMade, "POST /loans/requests", _loan_request_made, _optional_meeting, _none,
                              new_ids=(("request_id", LoanRequest),)),
    "loan_request.answered": Kind(RequestAnswered, "POST /loans/requests/{request_id}/answer", _loan_request_answered,
                                  _optional_meeting, _param("request_id")),
    "loan_request.decided": Kind(RequestDecided, "POST /loans/requests/{request_id}/decision", _loan_request_decided,
                                 _meeting_of_envelope, _param("request_id")),
    "loan.disbursement_requested": Kind(DisbursementRequested, "POST /loans/requests/{request_id}/disbursement",
                                        _disbursement_requested, _meeting_of_envelope, _param("request_id"),
                                        new_ids=(("@event", Proposal),)),
    "withdrawal.requested": Kind(WithdrawalRequested, "POST /meetings/{meeting_id}/withdrawals",
                                 _withdrawal_requested, _meeting_of_envelope, _meeting_param,
                                 new_ids=(("@event", Proposal),)),
    "proposal.consented": Kind(ProposalConsented, "POST /proposals/{proposal_id}/consent", _proposal_consented,
                               _proposal_meeting, lambda _ctx, body: {"proposal_id": _proposal_id(body)},
                               locked=False),   # her own "haan" may come from her own phone
    "cash.counted": Kind(CashCounted, "POST /meetings/{meeting_id}/cash-count", _cash_counted, _meeting_of_envelope,
                         _meeting_param),
    "meeting.closed": Kind(Nothing, "POST /meetings/{meeting_id}/close", _meeting_closed, _meeting_of_envelope,
                           _meeting_param),
    "meeting.seal_requested": Kind(Nothing, "POST /meetings/{meeting_id}/seal", _seal_requested,
                                   _meeting_of_envelope, _meeting_param),
    "signature.offline": Kind(OfflineSignature, "POST /proposals/{proposal_id}/signatures", _offline_signature,
                              _signature_meeting, lambda ctx, body: {"proposal_id": _subject(ctx, body)[1]}),
    "utterance.recorded": Kind(UtteranceRecorded, "POST /meetings/{meeting_id}/utterances", _utterance_recorded,
                               _meeting_of_envelope, _meeting_param, new_ids=(("utterance_id", Utterance),)),
}


def new_ids_free(ctx: Context, kind: Kind, body: Any) -> None:
    """Ids the phone made must be well formed and unused: refuse one that names another row. (A
    row of another group is hidden here; its insert then fails, and sync.service refuses it.)"""
    for field, model in kind.new_ids:
        value = ctx.envelope.id if field == "@event" else getattr(body, field)
        if not is_id(value):
            fail("bad_id", "sync_bad_id", 422)
        if ctx.session.get(model, value) is not None:
            fail("id_taken", "sync_id_taken", 409)


def place(ctx: Context, kind: Kind, body: Any) -> None:
    """Step 6: the meeting the event writes in agrees with the envelope, and is this phone's."""
    ctx.meeting = kind.where(ctx, body)
    if ctx.meeting is None:
        return
    if ctx.envelope.meeting_id != ctx.meeting.id:
        fail("meeting_mismatch", "sync_meeting_mismatch", 409)
    if kind.locked and ctx.meeting.device_id != ctx.envelope.device_id:
        fail("meeting_locked", "sync_meeting_locked", 409)


def apply_event(ctx: Context, kind: Kind, body: Any) -> dict[str, Any]:
    """Step 7: run one event as its online twin would, with its role check. Raises ApiError."""
    from ..routes.access import RULES, allowed_with

    rule = RULES[kind.twin]
    if not allowed_with(ctx.session, ctx.person, rule, kind.params(ctx, body), group_id=ctx.envelope.group_id):
        fail("not_allowed", "not_allowed", 403)
    new_ids_free(ctx, kind, body)
    return kind.apply(ctx, body)
