"""Changing a loan after it is paid out, only through approved proposals.

- `reschedule` (kind "loan_reschedule", two office bearers): new terms for what she still owes,
  from today. The principal left becomes the new schedule's principal; interest already due and
  unpaid is carried into its first instalment. The old schedule is kept.
- `write_off` (kind "loan_write_off", all three office bearers and a resolution): the principal
  left is written off as the group's loss (expense:written_off). Unpaid interest was never
  counted as income (interest is counted when paid), so there is nothing more to undo.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlmodel import Session

from ..approvals.models import Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import fail
from ..core.phrases import Line, say
from ..core.time import today as today_
from ..ledger.accounts import WRITE_OFF, loan_code
from ..ledger.dates import entry_day
from ..ledger.postings import credit, debit, post
from ..meetings.states import clean_text
from ..models import Meeting
from .disburse import Terms, last_seq, write_schedule
from .models import Loan, LoanSchedule
from .repayment import ACTIVE, WRITTEN_OFF, get_loan, member_loans
from .schedule import FREQUENCIES, METHODS

RESCHEDULE, WRITE_OFF_KIND = "loan_reschedule", "loan_write_off"


def _live(session: Session, loan: Loan, day: date):
    if loan.status != ACTIVE:
        fail("loan_not_active", "loan_not_active", 409)
    state = member_loans(session, loan.group_id, loan.member_id).by_id(loan.id)
    if state.outstanding <= 0:
        fail("loan_not_active", "loan_not_active", 409)
    carried = sum(s.unpaid_interest for s in state.due_by(day))
    return state, carried


def _int(value: Any, low: int, top: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= top:
        fail("loan_terms", "loan_terms", 422)
    return value


def propose_reschedule(session: Session, loan_id: str, *, months: int, moratorium_months: int = 0,
                       method: str | None = None, frequency: str | None = None, reason: str, requested_by: str,
                       meeting_id: str | None = None, today: date) -> Proposal:
    """`reschedule`: new terms for what she owes, asked of two office bearers with the reason. It
    waits as a draft for her own "haan" to the new terms (approvals.give_consent)."""
    from ..registry.bylaws import bylaws_on

    loan = get_loan(session, loan_id)
    state, carried = _live(session, loan, today)
    current = state.schedule
    rules = bylaws_on(session, loan.group_id, today).rules
    months = _int(months, 1, rules.loan_period_months)
    moratorium_months = _int(moratorium_months, 0, months - 1)
    method, frequency = method or current.method, frequency or current.frequency
    if method not in METHODS or frequency not in FREQUENCIES:
        fail("loan_terms", "loan_terms", 422)
    clean = clean_text(reason)
    if not clean:
        fail("reason_needed", "meeting_reason_needed", 422)
    return create_proposal(session, loan.group_id, RESCHEDULE,
                           {"loan_id": loan.id, "member_id": loan.member_id, "outstanding": state.outstanding,
                            "carried_interest": carried, "months": months, "moratorium_months": moratorium_months,
                            "method": method, "frequency": frequency, "reason": clean},
                           requested_by=requested_by, meeting_id=meeting_id, for_member_id=loan.member_id)


def _day_of(session: Session, p: Proposal) -> date:
    meeting = session.get(Meeting, p.meeting_id) if p.meeting_id else None
    return meeting.date if meeting is not None else today_()


@executor(RESCHEDULE)
def _reschedule(session: Session, p: Proposal) -> dict[str, Any]:
    data = payload_of(p)
    loan = get_loan(session, data["loan_id"])
    day = _day_of(session, p)
    state, carried = _live(session, loan, day)
    if state.outstanding != data["outstanding"]:
        fail("loan_changed", "loan_changed", 409)
    current: LoanSchedule = state.schedule
    terms = Terms(data["months"], data["moratorium_months"], data["method"], data["frequency"], current.rate_num)
    plan = write_schedule(session, loan, version=current.version + 1, after_seq=last_seq(session, loan.group_id),
                          starts_on=day, principal=state.outstanding, terms=terms, carried_interest=carried,
                          proposal_id=p.id)
    return {"loan_id": loan.id, "version": current.version + 1, "principal": state.outstanding,
            "carried_interest": carried, "instalments": len(plan), "first_due": plan[0].due_on.isoformat()}


def propose_write_off(session: Session, loan_id: str, *, resolution: str, requested_by: str, meeting_id: str | None,
                      today: date) -> Proposal:
    """`write_off`: the group's resolution, for all three office bearers to sign, in an open meeting."""
    loan = get_loan(session, loan_id)
    state, _ = _live(session, loan, today)
    clean = clean_text(resolution, 500)
    if not clean:
        fail("resolution_required", "bylaws_resolution_required", 422)
    return create_proposal(session, loan.group_id, WRITE_OFF_KIND,
                           {"loan_id": loan.id, "member_id": loan.member_id, "amount": state.outstanding,
                            "resolution": clean},
                           requested_by=requested_by, meeting_id=meeting_id, for_member_id=loan.member_id)


@executor(WRITE_OFF_KIND)
def _write_off(session: Session, p: Proposal) -> dict[str, Any]:
    data = payload_of(p)
    loan = get_loan(session, data["loan_id"])
    state, _ = _live(session, loan, _day_of(session, p))
    if state.outstanding != data["amount"]:
        fail("loan_changed", "loan_changed", 409)
    entry = post(session, loan.group_id, [debit(WRITE_OFF, state.outstanding),
                                          credit(loan_code(loan.member_id), state.outstanding)],
                 key=f"proposal:{p.id}", kind="write_off", created_by=p.requested_by,
                 narration=f"Loan written off: {data['resolution']}"[:300], meeting_id=p.meeting_id,
                 member_id=loan.member_id, proposal_id=p.id)
    loan.status, loan.closed_on, loan.write_off_entry_id = WRITTEN_OFF, entry_day(entry.created_at), entry.id
    session.add(loan)
    session.flush()
    return {"loan_id": loan.id, "entry_id": entry.id, "written_off": state.outstanding}


def describe_change(session: Session, p: Proposal, name: tuple[str, str]) -> Line:
    from ..voice.readback import to_hindi_words

    data = payload_of(p)
    if p.kind == RESCHEDULE:
        months = data["months"]
        return say("proposal_loan_reschedule", name=name, amount=data["outstanding"],
                   months=Line(to_hindi_words(months), str(months)))
    return say("proposal_loan_write_off", name=name, amount=data["amount"])
