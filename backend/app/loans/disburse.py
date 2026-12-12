"""Paying a loan out. `propose_disbursement` asks the office bearers (proposal kind "loan"); only
its executor, `disburse`, posts the money, opens the loan and writes its schedule.

A "loan" proposal made without a request (the assistant's quick path) pays out the same way, on
the bylaws' terms. The rules are checked again with today's balances when it executes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..approvals.models import CANCELLED as P_CANCELLED, EXPIRED, FAILED, REJECTED, Proposal
from ..approvals.proposals import create_proposal, executor, payload_of
from ..core.errors import ApiError, fail
from ..core.time import today as today_
from ..ledger.accounts import BANK, CASH, loan_code
from ..ledger.dates import entry_day
from ..ledger.engine import LOAN
from ..ledger.fund_actions import plan_for, refusal
from ..ledger.models import JournalEntry
from ..ledger.postings import credit, debit, post
from ..models import Meeting
from ..registry.bylaws import bylaws_on
from .models import Loan, LoanInstalment, LoanRequest, LoanSchedule
from .requests import APPROVED, DISBURSED, PROPOSED, get_request, lapse_if_due
from .schedule import FREQUENCIES, METHODS, Instalment, make_schedule, member_rate

FUND_SOURCES = ("group_fund", "cif", "rf", "bank_loan", "other")
PAID_FROM = ("cash", "bank")
DEAD = (REJECTED, EXPIRED, P_CANCELLED, FAILED)


@dataclass(frozen=True)
class Terms:
    months: int
    moratorium_months: int
    method: str
    frequency: str
    rate_percent_per_month: int

    def as_dict(self) -> dict[str, Any]:
        return {"months": self.months, "moratorium_months": self.moratorium_months, "method": self.method,
                "frequency": self.frequency}


def terms_for(session: Session, group_id: str, day: date, asked: dict[str, Any] | None = None) -> Terms:
    """The loan's terms: what was asked, within the bylaws in force on the day; the rest from them.
    The rate is always the bylaws'."""
    rules = bylaws_on(session, group_id, day).rules
    asked = asked or {}
    terms = Terms(asked.get("months", rules.loan_period_months),
                  asked.get("moratorium_months", rules.loan_moratorium_months),
                  asked.get("method", rules.loan_interest_method),
                  asked.get("frequency", rules.meeting_frequency),
                  rules.loan_interest_percent_per_month)
    for value in (terms.months, terms.moratorium_months):
        if isinstance(value, bool) or not isinstance(value, int):
            fail("loan_terms", "loan_terms", 422)
    if not 1 <= terms.months <= rules.loan_period_months:
        fail("loan_period_too_long", "loan_period_too_long", 422)
    if not 0 <= terms.moratorium_months < terms.months or terms.method not in METHODS \
            or terms.frequency not in FREQUENCIES:
        fail("loan_terms", "loan_terms", 422)
    return terms


def last_seq(session: Session, group_id: str) -> int:
    last = session.exec(select(JournalEntry.seq).where(JournalEntry.group_id == group_id)
                        .order_by(JournalEntry.seq.desc()).limit(1)).first()  # type: ignore[attr-defined]
    return last or 0


def write_schedule(session: Session, loan: Loan, *, version: int, after_seq: int, starts_on: date, principal: int,
                   terms: Terms, carried_interest: int = 0, proposal_id: str | None = None) -> list[Instalment]:
    """`make_schedule` for this loan, kept as a new version (append-only)."""
    rate = member_rate(terms.rate_percent_per_month)
    plan = make_schedule(principal, rate, months=terms.months, starts_on=starts_on, method=terms.method,
                         frequency=terms.frequency, moratorium_months=terms.moratorium_months,
                         carried_interest=carried_interest)
    schedule = LoanSchedule(loan_id=loan.id, group_id=loan.group_id, version=version, after_seq=after_seq,
                            starts_on=starts_on, principal=principal, carried_interest=carried_interest,
                            rate_num=rate[0], rate_den=rate[1], method=terms.method, frequency=terms.frequency,
                            months=terms.months, moratorium_months=terms.moratorium_months, proposal_id=proposal_id)
    session.add(schedule)
    session.flush()
    for i in plan:
        session.add(LoanInstalment(schedule_id=schedule.id, group_id=loan.group_id, number=i.number, due_on=i.due_on,
                                   principal=i.principal, interest=i.interest))
    session.flush()
    return plan


def propose_disbursement(session: Session, request_id: str, *, fund_source: str = "group_fund",
                         paid_from: str = "cash", terms: dict[str, Any] | None = None, requested_by: str,
                         meeting_id: str | None, today: date, id: str | None = None) -> Proposal:
    """`propose_disbursement`: an approved request goes to the office bearers. Never posts."""
    row = lapse_if_due(session, get_request(session, request_id), today)
    if row.status == PROPOSED and row.proposal_id:
        earlier = session.get(Proposal, row.proposal_id)
        if earlier is not None and earlier.status in DEAD:
            row.status = APPROVED
    if row.status != APPROVED:
        fail("loan_not_approved", "loan_not_approved", 409)
    if fund_source not in FUND_SOURCES or paid_from not in PAID_FROM:
        fail("loan_terms", "loan_terms", 422)
    asked = {"months": row.period_months, **(terms or {})}
    meeting = session.get(Meeting, meeting_id) if meeting_id else None
    chosen = terms_for(session, row.group_id, meeting.date if meeting else today, asked)
    p = create_proposal(session, row.group_id, LOAN,
                        {"member_id": row.member_id, "amount": row.amount, "request_id": row.id,
                         "fund_source": fund_source, "paid_from": paid_from, "terms": chosen.as_dict(),
                         "purpose": row.purpose},
                        requested_by=requested_by, meeting_id=meeting_id, for_member_id=row.member_id,
                        consent=f"loan_request:{row.id}", id=id)  # she said "haan" to her request's read-back
    row.status, row.proposal_id = PROPOSED, p.id
    session.add(row)
    session.flush()
    return p


@executor(LOAN)
def disburse(session: Session, p: Proposal) -> dict[str, Any]:
    """`disburse`: the approved proposal becomes a loan, its posting and its schedule."""
    from ..approvals.proposals import _member_name

    data = payload_of(p)
    amount = int(data["amount"])
    request = session.get(LoanRequest, data["request_id"]) if data.get("request_id") else None
    if request is not None and (request.status != PROPOSED or request.proposal_id != p.id or request.amount != amount):
        fail("loan_request_changed", "loan_request_changed", 409)
    plan = plan_for(session, p.group_id, p.for_member_id, LOAN, amount)
    if plan.problems:
        line = refusal(plan, _member_name(session, p.for_member_id))
        raise ApiError(409, plan.problems[0], line.show, speak=line.speak, show=line.show)
    meeting = session.get(Meeting, p.meeting_id) if p.meeting_id else None
    terms = terms_for(session, p.group_id, meeting.date if meeting else today_(), data.get("terms"))
    paid_from = data.get("paid_from", "cash")
    entry = post(session, p.group_id, [debit(loan_code(p.for_member_id), amount),
                                       credit(BANK if paid_from == "bank" else CASH, amount)],
                 key=f"proposal:{p.id}", kind=LOAN, created_by=p.requested_by, narration="Approved loan",
                 meeting_id=p.meeting_id, member_id=p.for_member_id, proposal_id=p.id)
    day = entry_day(entry.created_at)
    loan = Loan(group_id=p.group_id, member_id=p.for_member_id, request_id=request.id if request else None,
                proposal_id=p.id, entry_id=entry.id, amount=amount, fund_source=data.get("fund_source", "group_fund"),
                paid_from=paid_from, disbursed_on=day)
    session.add(loan)
    session.flush()
    plan_rows = write_schedule(session, loan, version=1, after_seq=entry.seq, starts_on=day, principal=amount,
                               terms=terms, proposal_id=p.id)
    if request is not None:
        request.status, request.loan_id = DISBURSED, loan.id
        session.add(request)
    session.flush()
    after = plan.balance_after
    return {"entry_id": entry.id, "savings_after": after.savings_total, "loan_after": after.loan_principal,
            "fund_after": plan.fund_after, "loan": True, "loan_id": loan.id, "instalments": len(plan_rows),
            "first_due": plan_rows[0].due_on.isoformat(), "first_instalment": plan_rows[0].total,
            "total_interest": sum(i.interest for i in plan_rows)}
