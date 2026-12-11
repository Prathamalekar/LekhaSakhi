"""The group's own money in a meeting (`add_group_transaction`): a bank deposit or withdrawal, a
repayment to the VO or CLF, an expense, a grant or fund received, another receipt.

Every amount is read back and needs "haan" first. Then money coming in posts at once; money
going out of the cash box or the bank becomes a proposal the office bearers sign
(proposal kind "group_payment"), and posts only when it executes.

    pending ──"haan"──▶ posted (money in)
       │       └──────▶ proposed ──approved──▶ posted (money out)
       └──"nahi", or the meeting closes──▶ cancelled

Mode is LokOS's Cash, Bank or Online: cash moves the cash box, bank and online move the bank.
"""

from __future__ import annotations

from typing import Any

from sqlmodel import Session, select

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.money import rupees
from ..core.phrases import Line, say
from ..core.time import now
from ..ledger.accounts import (BANK, BORROWING, CASH, EXPENSES, GRANTS, INTEREST_PAID, OTHER_INCOME,
                               accounts_by_code)
from ..ledger.positions import balance_of
from ..registry.bylaws import check_amount
from ..ledger.postings import Line as LedgerLine, credit, debit, post
from .models import GroupTransaction, Meeting
from .states import clean_text, require_open

PENDING, POSTED, PROPOSED, CANCELLED = "pending", "posted", "proposed", "cancelled"
INCOMING = ("grant", "other_receipt")
OUTGOING = ("bank_deposit", "bank_withdrawal", "vo_repayment", "expense")
KINDS = INCOMING + OUTGOING
MODES = ("cash", "bank", "online")
INSTITUTIONS = ("VO", "CLF", "SRLM", "Bank", "Others")
NEEDS_PURPOSE = ("grant", "other_receipt", "expense")
GROUP = "group"            # the journal entry kind


def _money_account(mode: str) -> str:
    return CASH if mode == "cash" else BANK


def lines_for(kind: str, amount: int, *, mode: str, institution: str = "", interest: int = 0) -> list[LedgerLine]:
    """The journal lines for one group transaction."""
    money = _money_account(mode)
    if kind == "grant":
        return [debit(money, amount), credit(GRANTS, amount)]
    if kind == "other_receipt":
        return [debit(money, amount), credit(OTHER_INCOME, amount)]
    if kind == "bank_deposit":
        return [debit(BANK, amount), credit(CASH, amount)]
    if kind == "bank_withdrawal":
        return [debit(CASH, amount), credit(BANK, amount)]
    if kind == "expense":
        return [debit(EXPENSES, amount), credit(money, amount)]
    if kind == "vo_repayment":
        lines: list[LedgerLine] = [debit(BORROWING[institution], amount - interest)] if amount > interest else []
        if interest:
            lines.append(debit(INTEREST_PAID, interest))
        return [*lines, credit(money, amount)]
    raise ValueError(f"unknown group transaction {kind!r}")


def _balance(session: Session, group_id: str, code: str) -> int:
    account = accounts_by_code(session, group_id).get(code)
    return balance_of(session, account) if account is not None else 0


def _paying_account(kind: str, mode: str) -> str:
    return {"bank_deposit": CASH, "bank_withdrawal": BANK}.get(kind, _money_account(mode))


def _check_funds(session: Session, group_id: str, kind: str, amount: int, mode: str, institution: str,
                 interest: int) -> None:
    """Money out needs it in the books: the cash box or bank must hold it, and a repayment needs a loan."""
    if kind not in OUTGOING:
        return
    if kind == "vo_repayment" and amount - interest > _balance(session, group_id, BORROWING[institution]):
        fail("no_group_loan", "group_tx_no_loan", 409)
    if amount > _balance(session, group_id, _paying_account(kind, mode)):
        fail("not_enough", "group_tx_not_enough", 409)


def add_group_transaction(session: Session, meeting: Meeting, kind: str, *, amount: int, created_by: str,
                          mode: str = "cash", institution: str = "", interest: int = 0, reference: str = "",
                          purpose: str = "", id: str | None = None) -> GroupTransaction:
    """Record what was said as pending, to be read back. Nothing moves before "haan"."""
    require_open(meeting)
    if kind not in KINDS:
        fail("unknown_kind", "group_tx_kind", 422)
    check_amount(session, meeting.group_id, amount, day=meeting.date)
    rupees(interest, "interest")
    if amount == 0:
        fail("zero_amount", "group_tx_amount", 422)
    if mode not in MODES:
        fail("unknown_mode", "group_tx_mode", 422)
    if kind in ("bank_deposit", "bank_withdrawal"):
        mode, institution = "cash", "Bank"
    if institution and institution not in INSTITUTIONS:
        fail("unknown_institution", "group_tx_institution", 422)
    if kind == "vo_repayment" and institution not in BORROWING:
        fail("unknown_institution", "group_tx_institution", 422)
    if interest and (kind != "vo_repayment" or interest > amount):
        fail("bad_interest", "group_tx_interest", 422)
    purpose = clean_text(purpose, 200)
    if kind in NEEDS_PURPOSE and not purpose:
        fail("purpose_needed", "group_tx_purpose", 422)
    _check_funds(session, meeting.group_id, kind, amount, mode, institution, interest)
    row = GroupTransaction(id=id or new_id(), group_id=meeting.group_id, meeting_id=meeting.id, kind=kind,
                           amount=amount, interest=interest, mode=mode, institution=institution,
                           reference=clean_text(reference, 40), purpose=purpose, created_by=created_by)
    session.add(row)
    session.flush()
    return row


def _purpose(text: str) -> Line:
    return Line(text, text)


def describe(kind: str, amount: int, *, purpose: str = "", institution: str = "", interest: int = 0) -> Line:
    """What the group transaction does, in one spoken sentence."""
    if kind == "vo_repayment":
        return say("group_tx_vo_repayment", amount=amount, interest=interest,
                   institution=Line(institution, institution))
    if kind in NEEDS_PURPOSE:
        return say(f"group_tx_{kind}", amount=amount, purpose=_purpose(purpose))
    return say(f"group_tx_{kind}", amount=amount)


def read_back(row: GroupTransaction) -> Line:
    return read_back_line(row.kind, row.amount, purpose=row.purpose, institution=row.institution, interest=row.interest)


def read_back_line(kind: str, amount: int, *, purpose: str = "", institution: str = "", interest: int = 0) -> Line:
    """The sentence, then "sahi hai?". The phone says the same words offline (voice/readback.ts)."""
    what = describe(kind, amount, purpose=purpose, institution=institution, interest=interest)
    question = say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def get_group_transaction(session: Session, row_id: str) -> GroupTransaction:
    row = session.get(GroupTransaction, row_id)
    if row is None:
        raise api_error("unknown_group_transaction", "group_tx_unknown", 404)
    return row


def confirm_group_transaction(session: Session, row: GroupTransaction, *, said: str,
                              confirmed_by: str) -> GroupTransaction:
    """After the read-back: "haan" posts money in, or asks the office bearers for money out; "nahi" cancels."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != PENDING:
        fail("not_pending", "group_tx_not_pending", 409)
    meeting = session.get(Meeting, row.meeting_id)
    require_open(meeting)
    answer = yes_no(said)
    if answer == NO:
        row.status, row.decided_at = CANCELLED, now()
    elif answer != YES:
        fail("say_again", "turn_say_again", 422)
    elif row.kind in INCOMING:
        entry = post(session, row.group_id, lines_for(row.kind, row.amount, mode=row.mode), key=f"group:{row.id}",
                     kind=GROUP, created_by=confirmed_by, narration=row.kind, meeting_id=row.meeting_id)
        row.status, row.entry_id, row.decided_at = POSTED, entry.id, now()
    else:
        _check_funds(session, row.group_id, row.kind, row.amount, row.mode, row.institution, row.interest)
        p = create_proposal(session, row.group_id, "group_payment",
                            {"group_transaction_id": row.id, "kind": row.kind, "amount": row.amount,
                             "interest": row.interest, "mode": row.mode, "institution": row.institution,
                             "reference": row.reference, "purpose": row.purpose},
                            requested_by=confirmed_by, meeting_id=row.meeting_id)
        row.status, row.proposal_id = PROPOSED, p.id
    session.add(row)
    session.flush()
    return row


@executor("group_payment")
def _pay(session: Session, p: Proposal) -> dict[str, Any]:
    """The office bearers approved money out of the cash box or bank: post it, checking funds again."""
    data = payload_of(p)
    row = session.get(GroupTransaction, data["group_transaction_id"])
    if row is None or row.status != PROPOSED or row.proposal_id != p.id:
        raise api_error("not_proposed", "group_tx_not_pending", 409)
    _check_funds(session, row.group_id, row.kind, row.amount, row.mode, row.institution, row.interest)
    entry = post(session, row.group_id, lines_for(row.kind, row.amount, mode=row.mode, institution=row.institution,
                                                  interest=row.interest),
                 key=f"proposal:{p.id}", kind=GROUP, created_by=p.requested_by, narration=row.kind,
                 meeting_id=row.meeting_id, proposal_id=p.id)
    row.status, row.entry_id, row.decided_at = POSTED, entry.id, now()
    session.add(row)
    return {"entry_id": entry.id, "group_transaction_id": row.id}


def describe_payment(p: Proposal) -> Line:
    data = payload_of(p)
    return describe(data["kind"], data["amount"], purpose=data.get("purpose", ""),
                    institution=data.get("institution", ""), interest=data.get("interest", 0))


def status_of(session: Session, row: GroupTransaction) -> str:
    """Where it stands: a proposal that was turned down, expired or failed says so."""
    if row.status == PROPOSED and row.proposal_id:
        p = session.get(Proposal, row.proposal_id)
        if p is not None and p.status in ("rejected", "expired", "cancelled", "failed"):
            return p.status
    return row.status


def of_meeting(session: Session, meeting: Meeting) -> list[GroupTransaction]:
    return list(session.exec(select(GroupTransaction).where(GroupTransaction.meeting_id == meeting.id)
                             .order_by(GroupTransaction.id)).all())


def cancel_pending(session: Session, meeting: Meeting) -> None:
    """The meeting is closing: what never got its "haan" never counts."""
    for row in of_meeting(session, meeting):
        if row.status == PENDING:
            row.status, row.decided_at = CANCELLED, now()
            session.add(row)
    session.flush()
