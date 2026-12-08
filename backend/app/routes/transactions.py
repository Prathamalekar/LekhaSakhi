"""Pending entry -> "haan" -> confirmed, or "nahi" -> corrected. Nothing is saved before "haan"."""

import json

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..core.phrases import say
from ..language.speak_numbers import read_back
from ..ledger.engine import (CONFIRMED, CORRECTED, PENDING, Payment, apply_confirmed, confirm, normalise_payment,
                             field_totals, plan_entries, split_repayment, unusual_reasons)
from ..identity import Person, current_person
from ..ledger.postings import TURN, post, turn_lines
from ..models import Attendance, Member, Transaction
from ..core.errors import ApiError
from ..schemas import ConfirmOut, CorrectIn, SplitOut, TransactionCreate, TransactionOut
from .common import (balance_of, entry_out, get_session, log_event, member_out, name_of,
                     pending_rows, phrase, require_open, rules_of, the_group, the_meeting,
                     the_member, to_entry)

router = APIRouter()


def _payment_out(session: Session, meeting_id: str, member: Member) -> TransactionOut:
    """Describe the member's current pending entry: rows, split preview, unusual reasons, read-back."""
    group = the_group(session)
    rows = pending_rows(session, meeting_id, member.id)
    if not rows:
        raise ApiError(409, "nothing_pending", "There is no pending entry for this member.")
    said = field_totals([to_entry(r) for r in rows])
    payment = Payment(**said)
    balance, rules = balance_of(session, member), rules_of(session, group)
    split = None
    shortfall_line = None
    if payment.repayment:
        s = split_repayment(payment.repayment, balance.loan_principal, rules.interest_rate_percent_per_month,
                            rules.meetings_per_month)
        split = SplitOut(**s.__dict__)
        if s.shortfall:
            shortfall_line = phrase(say("interest_shortfall", amount=s.shortfall))
    fields = {f: (v or None) for f, v in said.items()}
    return TransactionOut(
        id=rows[0].id, meeting_id=meeting_id, member_id=member.id, status=PENDING,
        savings=payment.savings, repayment=payment.repayment, fine=payment.fine, total=payment.total,
        entries=[entry_out(r) for r in rows], split=split,
        unusual=unusual_reasons(payment, balance, rules),
        read_back=phrase(read_back(name_of(member), fields["savings"], fields["repayment"], fields["fine"])),
        shortfall_line=shortfall_line)


def _add_rows(session: Session, entries, meeting_id: str, member_id: str, extra: dict) -> None:
    for e in entries:
        session.add(Transaction(meeting_id=meeting_id, member_id=member_id, type=e.type,
                                amount=e.amount, status=PENDING, **extra))


def _row(session: Session, transaction_id: str) -> Transaction:
    row = session.get(Transaction, transaction_id)
    if row is None:
        raise ApiError(404, "unknown_transaction", f"No transaction with id {transaction_id}.")
    if row.status != PENDING:
        raise ApiError(409, "not_pending", f"Transaction {transaction_id} is already {row.status}.")
    return row


@router.post("/transactions", response_model=TransactionOut)
def create(body: TransactionCreate, session: Session = Depends(get_session)) -> TransactionOut:
    """Save what was understood as PENDING, and return the read-back to speak."""
    meeting = the_meeting(session, body.meeting_id)
    require_open(meeting)
    member = the_member(session, body.member_id)
    group = the_group(session)
    if member.group_id != group.id:
        raise ApiError(422, "unknown_member", "This member is not in the group.")
    absent = session.exec(select(Attendance).where(
        Attendance.meeting_id == meeting.id, Attendance.member_id == member.id,
        Attendance.present == False)).first()  # noqa: E712
    if absent is not None:
        raise ApiError(409, "not_present", f"{member.name_roman} is marked absent.",
                       speak=None, show=f"{member.name_roman} is marked absent.")

    payment = Payment(savings=body.savings, repayment=body.repayment, fine=body.fine)
    # By definition: kisht can't exceed her loan + interest (no loan: no kisht). The rest is her bachat.
    balance = balance_of(session, member)
    payment, moved = normalise_payment(payment, balance, rules_of(session, group))
    entries = plan_entries(payment, balance, rules_of(session, group), member_id=member.id)
    if not entries:
        raise ApiError(422, "nothing_to_save", "All amounts are zero.")

    # A new entry replaces an unfinished one from an earlier try: keep it, marked corrected.
    for old in pending_rows(session, meeting.id, member.id):
        old.status = CORRECTED
        session.add(old)
    extra = {"transcript": body.transcript, "confidence": body.confidence, "source": body.source,
             "alternatives": json.dumps([a.model_dump() for a in body.alternatives], ensure_ascii=False)}
    _add_rows(session, entries, meeting.id, member.id, extra)
    session.flush()
    out = _payment_out(session, meeting.id, member)
    out.unusual = moved + out.unusual
    log_event(session, "read_back", meeting.id, member.id, savings=out.savings,
              repayment=out.repayment, fine=out.fine, unusual=out.unusual, source=body.source)
    session.commit()
    return out


@router.post("/transactions/{transaction_id}/confirm", response_model=ConfirmOut)
def confirm_entry(transaction_id: str, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> ConfirmOut:
    """After "haan": confirm every pending row of this member's entry and post it to the books."""
    row = _row(session, transaction_id)
    meeting = the_meeting(session, row.meeting_id)
    require_open(meeting)
    member = the_member(session, row.member_id)
    group = the_group(session)
    rows = pending_rows(session, meeting.id, member.id)
    confirmed = confirm(to_entry(r) for r in rows)
    new_balance = apply_confirmed(balance_of(session, member), confirmed)   # refuses a loan below zero
    entry = post(session, group.id, turn_lines(member.id, confirmed), key=f"turn:{rows[0].id}", kind=TURN,
                 created_by=person.id, narration="Meeting turn", meeting_id=meeting.id, member_id=member.id)
    for r in rows:
        r.status, r.entry_id = CONFIRMED, entry.id
        session.add(r)
    log_event(session, "confirmed", meeting.id, member.id, rows=[r.id for r in rows], entry=entry.id,
              savings_total=new_balance.savings_total, loan_principal=new_balance.loan_principal)
    session.commit()
    return ConfirmOut(member=member_out(session, member, group), entries=[entry_out(r) for r in rows],
                      line=phrase(say("saved")))


@router.post("/transactions/{transaction_id}/correct", response_model=TransactionOut)
def correct_entry(transaction_id: str, body: CorrectIn, session: Session = Depends(get_session)) -> TransactionOut:
    """After "nahi": replace one field. The old rows stay in history as corrected."""
    row = _row(session, transaction_id)
    meeting = the_meeting(session, row.meeting_id)
    require_open(meeting)
    member = the_member(session, row.member_id)
    group = the_group(session)
    rows = pending_rows(session, meeting.id, member.id)
    old = [r for r in rows if to_entry(r).field == body.field]
    for r in old:
        r.status = CORRECTED
        session.add(r)
    new_entries = plan_entries(Payment(**{body.field: body.amount}), balance_of(session, member),
                               rules_of(session, group), member_id=member.id)
    template = rows[0]
    _add_rows(session, new_entries, meeting.id, member.id,
              {"transcript": template.transcript, "confidence": template.confidence,
               "source": template.source, "alternatives": template.alternatives})
    session.flush()
    log_event(session, "corrected", meeting.id, member.id, field=body.field,
              old_rows=[r.id for r in old], old_amount=sum(r.amount for r in old), new_amount=body.amount)
    out = _payment_out(session, meeting.id, member)
    session.commit()
    return out
