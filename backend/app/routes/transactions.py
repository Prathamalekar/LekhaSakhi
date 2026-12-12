"""Turns over HTTP (app.meetings.turns): pending entry -> "haan" -> confirmed, or "nahi" -> corrected.
Nothing is saved to the books before "haan".

Today's web screens call /transactions, which starts (or resumes) the member's turn on this device.
Those three routes are deprecated: the app uses /meetings/{id}/turns and /turns/..., the same steps
by turn id, with the spoken "haan" and corrections after it.
"""

import json

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..core.audit import audit
from ..core.errors import ApiError
from ..core.phrases import say
from ..identity import Person, current_person
from ..ledger.engine import CONFIRMED, PENDING, Entry, Payment, field_totals
from ..meetings.agenda import dues_of, dues_line
from ..meetings.referee import clear_recheck, open_rechecks
from ..meetings.schemas import (ConfirmTurnIn, CorrectTurnIn, CorrectTurnOut, DuesOut, RecheckClearIn, RecheckOut,
                                RecordIn, TurnIn, TurnOut)
from ..meetings.turns import (Heard, Turn, alternatives_json, confirm_turn, correct_turn, device_of, get_turn,
                              name_of, readback, record_turn, start_turn, turn_rows)
from ..models import Member, Transaction
from ..schemas import ConfirmOut, CorrectIn, SplitOut, TransactionCreate, TransactionOut
from .common import entry_out, get_session, log_event, member_out, phrase, the_group, the_meeting, the_member
from .proposals import proposal_out

router = APIRouter()


def payment_out(session: Session, turn: Turn, moved: list[str] | None = None) -> TransactionOut:
    """Her pending entry: rows, split preview, unusual reasons, and the read-back to speak."""
    rb = readback(session, turn)
    return TransactionOut(
        id=rb.rows[0].id, turn_id=turn.id, meeting_id=turn.meeting_id, member_id=turn.member_id, status=PENDING,
        savings=rb.payment.savings, repayment=rb.payment.repayment, fine=rb.payment.fine, total=rb.payment.total,
        entries=[entry_out(r) for r in rb.rows], split=SplitOut(**rb.split.__dict__) if rb.split else None,
        unusual=(moved or []) + rb.unusual, read_back=phrase(rb.line),
        shortfall_line=phrase(rb.shortfall) if rb.shortfall else None)


def dues_out(dues, member: Member) -> DuesOut:
    return DuesOut(member_id=dues.member_id, savings=dues.savings, voluntary=dues.voluntary, interest=dues.interest,
                   instalment=dues.instalment, fines=dues.fines, arrears=dues.arrears, total=dues.total,
                   paid=dict(dues.paid), left=dues.left, line=phrase(dues_line(name_of(member), dues)))


def turn_out(session: Session, turn: Turn) -> TurnOut:
    meeting, member = the_meeting(session, turn.meeting_id), the_member(session, turn.member_id)
    return TurnOut(id=turn.id, meeting_id=turn.meeting_id, member_id=turn.member_id, status=turn.status,
                   paid_by_member_id=turn.paid_by_member_id, dues=dues_out(dues_of(session, meeting, member.id), member),
                   recheck=turn.recheck if turn.recheck_cleared_at is None else None)


def recheck_out(session: Session, turn: Turn) -> RecheckOut:
    member = the_member(session, turn.member_id)
    recorded = field_totals([Entry(r.type, r.amount, r.status) for r in turn_rows(session, turn, CONFIRMED)])
    return RecheckOut(turn_id=turn.id, meeting_id=turn.meeting_id, member_id=turn.member_id, reason=turn.recheck,
                      recorded={f: recorded.get(f, 0) for f in ("savings", "repayment", "fine")},
                      heard=json.loads(turn.recheck_heard or "{}"), cleared_by=turn.recheck_cleared_by,
                      cleared_at=turn.recheck_cleared_at, note=turn.recheck_note,
                      line=phrase(say(f"recheck_{turn.recheck}", name=name_of(member))))


def _record(session: Session, turn: Turn, body: RecordIn | TransactionCreate) -> TransactionOut:
    heard = Heard(body.transcript, alternatives_json([a.model_dump() for a in body.alternatives]), body.confidence,
                  body.source)
    moved = record_turn(session, turn, Payment(savings=body.savings, repayment=body.repayment, fine=body.fine), heard)
    out = payment_out(session, turn, moved)
    log_event(session, "read_back", turn.meeting_id, turn.member_id, savings=out.savings,
              repayment=out.repayment, fine=out.fine, unusual=out.unusual, source=body.source)
    session.commit()
    return out


def _confirmed(session: Session, turn: Turn, person: Person, said: str | None) -> ConfirmOut:
    entry = confirm_turn(session, turn, said=said, confirmed_by=person.id)
    member, group = the_member(session, turn.member_id), the_group(session)
    done = turn_rows(session, turn, CONFIRMED)
    log_event(session, "confirmed", turn.meeting_id, turn.member_id, rows=[r.id for r in done], entry=entry.id)
    session.commit()
    return ConfirmOut(member=member_out(session, member, group), entries=[entry_out(r) for r in done],
                      line=phrase(say("saved")))


def _pending_row(session: Session, transaction_id: str) -> Transaction:
    row = session.get(Transaction, transaction_id)
    if row is None:
        raise ApiError(404, "unknown_transaction", f"No transaction with id {transaction_id}.")
    if row.status != PENDING:
        raise ApiError(409, "not_pending", f"Transaction {transaction_id} is already {row.status}.")
    return row


def _turn_of(session: Session, row: Transaction) -> Turn:
    if row.turn_id is None:
        raise ApiError(409, "not_pending", "This entry was made before turns; say it again.")
    return get_turn(session, row.turn_id)


# ---- Today's screens ---------------------------------------------------------------------------

@router.post("/transactions", response_model=TransactionOut, deprecated=True)
def create(body: TransactionCreate, session: Session = Depends(get_session),
           person: Person = Depends(current_person)) -> TransactionOut:
    """Save what was understood as PENDING in her turn on this device, and return the read-back."""
    meeting = the_meeting(session, body.meeting_id)
    turn = start_turn(session, meeting, body.member_id, device=device_of(person), started_by=person.id)
    return _record(session, turn, body)


@router.post("/transactions/{transaction_id}/confirm", response_model=ConfirmOut, deprecated=True)
def confirm_entry(transaction_id: str, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> ConfirmOut:
    """After "haan": confirm her pending rows and post them to the books."""
    return _confirmed(session, _turn_of(session, _pending_row(session, transaction_id)), person, None)


@router.post("/transactions/{transaction_id}/correct", response_model=TransactionOut, deprecated=True)
def correct_entry(transaction_id: str, body: CorrectIn, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> TransactionOut:
    """After "nahi": replace one field. The old rows stay in history as corrected."""
    turn = _turn_of(session, _pending_row(session, transaction_id))
    correct_turn(session, turn, body.field, body.amount, requested_by=person.id)
    log_event(session, "corrected", turn.meeting_id, turn.member_id, field=body.field)
    out = payment_out(session, turn)
    session.commit()
    return out


# ---- Turns by id -------------------------------------------------------------------------------

@router.post("/meetings/{meeting_id}/turns", response_model=TurnOut)
def begin_turn(meeting_id: str, body: TurnIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> TurnOut:
    """Open her turn on this device, with what she owes today."""
    turn = start_turn(session, the_meeting(session, meeting_id), body.member_id, device=device_of(person),
                      started_by=person.id, paid_by=body.paid_by_member_id)
    out = turn_out(session, turn)
    session.commit()
    return out


@router.get("/turns/{turn_id}", response_model=TurnOut)
def one_turn(turn_id: str, session: Session = Depends(get_session)) -> TurnOut:
    return turn_out(session, get_turn(session, turn_id))


@router.post("/turns/{turn_id}/record", response_model=TransactionOut)
def record(turn_id: str, body: RecordIn, session: Session = Depends(get_session)) -> TransactionOut:
    return _record(session, get_turn(session, turn_id), body)


@router.post("/turns/{turn_id}/confirm", response_model=ConfirmOut)
def confirm(turn_id: str, body: ConfirmTurnIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> ConfirmOut:
    return _confirmed(session, get_turn(session, turn_id), person, body.said)


@router.get("/rechecks", response_model=list[RecheckOut])
def rechecks(session: Session = Depends(get_session)) -> list[RecheckOut]:
    """Confirmed turns the server referee marked, not yet checked: the bookkeeper's list."""
    return [recheck_out(session, t) for t in open_rechecks(session, the_group(session).id)]


@router.post("/turns/{turn_id}/recheck/clear", response_model=RecheckOut)
def clear(turn_id: str, body: RecheckClearIn, session: Session = Depends(get_session),
          person: Person = Depends(current_person)) -> RecheckOut:
    """She was asked, or the paper was checked: the note says what was found. A wrong amount is
    fixed with a correction (POST /turns/{turn_id}/correct), which the office bearers sign."""
    turn = clear_recheck(session, get_turn(session, turn_id), cleared_by=person.id, note=body.note)
    audit(session, "recheck_cleared", person.id, turn.id, {"reason": turn.recheck})
    session.commit()
    return recheck_out(session, turn)


@router.post("/turns/{turn_id}/correct", response_model=CorrectTurnOut)
def correct(turn_id: str, body: CorrectTurnIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> CorrectTurnOut:
    """Before "haan": the amount is replaced and read back again. After it: a correction proposal."""
    turn = get_turn(session, turn_id)
    result = correct_turn(session, turn, body.field, body.amount, reason=body.reason, requested_by=person.id)
    log_event(session, "corrected", turn.meeting_id, turn.member_id, field=body.field, after_haan=not result.pending)
    if result.pending:
        out = CorrectTurnOut(pending=payment_out(session, turn))
    else:
        audit(session, "turn_correction_proposed", person.id, turn.id, {"proposal_id": result.proposal.id})
        out = CorrectTurnOut(proposal=proposal_out(session, result.proposal))
    session.commit()
    return out
