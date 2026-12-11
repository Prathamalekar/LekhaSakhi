"""The loans module over HTTP: products, requests (read back, "haan"), appraisal, the group's
decision, disbursement and changes as proposals, schedules, the repayment split, overdue, and the
group's own loans. Nothing here moves money without an approved proposal or a "haan".
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..approvals.schemas import ProposalOut
from ..core.errors import fail
from ..core.settings import Settings
from ..identity import Person, current_person
from ..ledger.dates import financial_year_start
from ..loans.changes import propose_reschedule, propose_write_off
from ..loans.disburse import propose_disbursement
from ..loans.group_loans import (cash_credit_status, confirm_group_borrowing, get_group_loan, group_dues,
                                 read_back as group_read_back, record_group_borrowing, repay_group_loan,
                                 subvention_estimate)
from ..loans.models import GroupLoan, Loan, LoanInstalment, LoanRequest, LoanSchedule
from ..loans.products import list_products
from ..loans.repayment import close_loan, get_loan, loans_of, member_loans, overdue_in, split_repayment
from ..loans.requests import (appraisal_of, appraise, confirm_request, credit_plan, get_request, read_back,
                              record_group_decision, request_loan, requests_of)
from ..loans.schedule import group_rate, make_schedule, member_rate
from ..loans.schemas import (AppraisalOut, CashCreditOut, CreditPlanOut, GroupDuesOut, GroupLoanLineOut, GroupLoanOut,
                             LoanDetailOut, LoanOut, LoanRequestLineOut, LoanRequestOut, OverdueOut, ProductOut,
                             SchedulePreviewOut, SplitOut, SubventionOut)
from .common import get_session, get_settings, phrase, the_group, the_meeting, today
from .proposals import proposal_out

router = APIRouter()


class RequestIn(BaseModel):
    member_id: str
    amount: int = Field(strict=True, gt=0)
    purpose: str
    period_months: int = Field(strict=True, gt=0)
    category: str = "income"
    valid_until: date | None = None
    utterance: str = ""


class MyRequestIn(BaseModel):
    """Her own request from her own phone: the member is the path's."""
    amount: int = Field(strict=True, gt=0)
    purpose: str
    period_months: int = Field(strict=True, gt=0)
    utterance: str = ""


class AnswerIn(BaseModel):
    said: str


class DecisionIn(BaseModel):
    meeting_id: str
    decision: str                     # approved | declined
    yes: int = Field(strict=True, ge=0)
    no: int = Field(strict=True, ge=0)
    abstain: int = Field(default=0, strict=True, ge=0)


class TermsIn(BaseModel):
    months: int | None = Field(default=None, strict=True)
    moratorium_months: int | None = Field(default=None, strict=True)
    method: str | None = None
    frequency: str | None = None

    def asked(self) -> dict[str, Any]:
        return {k: v for k, v in self.model_dump().items() if v is not None}


class DisbursementIn(BaseModel):
    meeting_id: str
    fund_source: str = "group_fund"
    paid_from: str = "cash"
    terms: TermsIn = TermsIn()


class PreviewIn(BaseModel):
    amount: int = Field(strict=True, gt=0)
    months: int = Field(strict=True, gt=0)
    rate_percent_per_month: int | None = Field(default=None, strict=True, ge=0)
    rate_bp_per_year: int | None = Field(default=None, strict=True, ge=0)
    method: str = "declining"
    frequency: str = "monthly"
    moratorium_months: int = Field(default=0, strict=True, ge=0)
    starts_on: date


class RescheduleIn(BaseModel):
    months: int = Field(strict=True)
    moratorium_months: int = Field(default=0, strict=True)
    method: str | None = None
    frequency: str | None = None
    reason: str
    meeting_id: str | None = None


class WriteOffIn(BaseModel):
    meeting_id: str
    resolution: str


class GroupLoanIn(BaseModel):
    meeting_id: str
    institution: str                  # VO | CLF | Bank
    loan_type: str                    # cif | rf | term | cash_credit | other
    amount: int = Field(strict=True, gt=0)
    rate_bp_per_year: int = Field(strict=True, ge=0)
    period_months: int = Field(strict=True, gt=0)
    disbursed_on: date
    effective_on: date | None = None
    moratorium_months: int = Field(default=0, strict=True, ge=0)
    method: str = "declining"
    frequency: str = "monthly"
    lender_name: str = ""
    account_number: str = ""          # only its last four digits are kept
    fund_source: str = ""
    credit_limit: int = Field(default=0, strict=True, ge=0)
    drawing_power: int = Field(default=0, strict=True, ge=0)
    renewal_on: date | None = None
    mode: str = "bank"
    reference: str = ""


class GroupRepayIn(BaseModel):
    meeting_id: str
    amount: int = Field(strict=True, gt=0)
    mode: str = "cash"
    interest: int | None = Field(default=None, strict=True, ge=0)   # a cash credit: what the bank charged
    reference: str = ""


def _request_out(row: LoanRequest) -> dict[str, Any]:
    out = row.model_dump(exclude={"appraisal", "utterance"})
    out["appraisal"] = appraisal_of(row)
    return out


def _mine(session: Session, row: LoanRequest | Loan | GroupLoan) -> None:
    if row.group_id != the_group(session).id:
        fail("unknown_loan", "loan_unknown", 404)


# ---- Products, requests and the group's decision ----------------------------------------------

@router.get("/loans/products", response_model=list[ProductOut], response_model_exclude_unset=True)
def products(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> list[dict]:
    """`list_products`: the group's internal loan from the bylaws, and its own loans from lenders."""
    return list_products(session, the_group(session).id, today(settings))


@router.get("/loans/credit-plan", response_model=CreditPlanOut)
def plan(session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    """`credit_plan`: the Micro Credit Plan from the open requests."""
    out = credit_plan(session, the_group(session).id, today=today(settings))
    session.commit()
    return out


@router.post("/loans/schedule-preview", response_model=SchedulePreviewOut)
def preview(body: PreviewIn) -> dict:
    """`make_schedule` before anything is asked: the instalments and their totals."""
    if (body.rate_percent_per_month is None) == (body.rate_bp_per_year is None):
        fail("loan_terms", "loan_terms", 422)
    rate = member_rate(body.rate_percent_per_month) if body.rate_percent_per_month is not None \
        else group_rate(body.rate_bp_per_year)
    try:
        rows = make_schedule(body.amount, rate, months=body.months, starts_on=body.starts_on, method=body.method,
                             frequency=body.frequency, moratorium_months=body.moratorium_months)
    except ValueError:
        fail("loan_terms", "loan_terms", 422)
    return {"instalments": [{**asdict(i), "total": i.total} for i in rows],
            "principal": sum(i.principal for i in rows), "interest": sum(i.interest for i in rows),
            "total": sum(i.total for i in rows)}


@router.get("/loans/requests", response_model=list[LoanRequestOut])
def list_requests(status: str | None = None, session: Session = Depends(get_session),
                  settings: Settings = Depends(get_settings)) -> list[dict]:
    rows = requests_of(session, the_group(session).id, today=today(settings), status=status)
    out = [_request_out(r) for r in rows]   # before the commit, which expires the rows
    session.commit()
    return out


@router.post("/loans/requests", response_model=LoanRequestLineOut)
def new_request(body: RequestIn, session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                person: Person = Depends(current_person)) -> dict:
    """`request_loan`: saved as a draft and read back. Nothing counts before "haan"."""
    row = request_loan(session, the_group(session).id, body.member_id, amount=body.amount, purpose=body.purpose,
                       period_months=body.period_months, category=body.category, valid_until=body.valid_until,
                       utterance=body.utterance, requested_by=person.id, today=today(settings))
    out = {"request": _request_out(row), "line": phrase(read_back(session, row))}
    session.commit()
    return out


@router.post("/members/{member_id}/loan-requests", response_model=LoanRequestLineOut)
def my_request(member_id: str, body: MyRequestIn, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> dict:
    """`request_loan` from her own phone: the same draft and read-back; the group decides in its meeting."""
    row = request_loan(session, the_group(session).id, member_id, amount=body.amount, purpose=body.purpose,
                       period_months=body.period_months, utterance=body.utterance, requested_by=person.id,
                       today=today(settings))
    out = {"request": _request_out(row), "line": phrase(read_back(session, row))}
    session.commit()
    return out


@router.post("/loans/requests/{request_id}/answer", response_model=LoanRequestOut)
def answer_request(request_id: str, body: AnswerIn, session: Session = Depends(get_session)) -> dict:
    row = get_request(session, request_id)
    _mine(session, row)
    out = _request_out(confirm_request(session, row, said=body.said))
    session.commit()
    return out


@router.post("/loans/requests/{request_id}/appraise", response_model=AppraisalOut)
def appraise_request(request_id: str, session: Session = Depends(get_session),
                     settings: Settings = Depends(get_settings)) -> dict:
    """`appraise`: what the rules say, each said aloud. The group decides."""
    _mine(session, get_request(session, request_id))
    out = appraise(session, request_id, today=today(settings)).as_dict()
    session.commit()
    return out


@router.post("/loans/requests/{request_id}/decision", response_model=LoanRequestLineOut)
def decide(request_id: str, body: DecisionIn, session: Session = Depends(get_session),
           settings: Settings = Depends(get_settings)) -> dict:
    """`record_group_decision`: the group's yes or no with the tally, read back to the group."""
    _mine(session, get_request(session, request_id))
    row, line = record_group_decision(session, request_id, decision=body.decision, yes=body.yes, no=body.no,
                                      abstain=body.abstain, meeting=the_meeting(session, body.meeting_id),
                                      today=today(settings))
    out = {"request": _request_out(row), "line": phrase(line)}
    session.commit()
    return out


@router.post("/loans/requests/{request_id}/disbursement", response_model=ProposalOut)
def disbursement(request_id: str, body: DisbursementIn, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> ProposalOut:
    """`propose_disbursement`: an approved request goes to the office bearers; it never posts."""
    _mine(session, get_request(session, request_id))
    p = propose_disbursement(session, request_id, fund_source=body.fund_source, paid_from=body.paid_from,
                             terms=body.terms.asked(), requested_by=person.id, meeting_id=body.meeting_id,
                             today=today(settings))
    out = proposal_out(session, p)
    session.commit()
    return out


# ---- Loans ------------------------------------------------------------------------------------

def _loan_out(session: Session, loan: Loan, day: date) -> dict[str, Any]:
    state = member_loans(session, loan.group_id, loan.member_id).by_id(loan.id)
    late = overdue_in(state.live_slots(), day)
    return {**loan.model_dump(), "outstanding": state.outstanding, "overdue": asdict(late),
            "schedule_version": state.schedule.version if state.schedule else None}


@router.get("/loans", response_model=list[LoanOut])
def list_loans(member_id: str | None = None, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings)) -> list[dict]:
    day = today(settings)
    return [_loan_out(session, loan, day) for loan in loans_of(session, the_group(session).id, member_id)]


@router.get("/loans/{loan_id}", response_model=LoanDetailOut)
def loan_detail(loan_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    """The loan, every schedule version (the old ones kept), and what each current instalment was paid."""
    loan = get_loan(session, loan_id)
    _mine(session, loan)
    state = member_loans(session, loan.group_id, loan.member_id).by_id(loan.id)
    versions = []
    for schedule in session.exec(select(LoanSchedule).where(LoanSchedule.loan_id == loan.id)
                                 .order_by(LoanSchedule.version)).all():
        rows = session.exec(select(LoanInstalment).where(LoanInstalment.schedule_id == schedule.id)
                            .order_by(LoanInstalment.number)).all()
        versions.append({**schedule.model_dump(), "instalments": [r.model_dump() for r in rows]})
    paid = [{"number": s.number, "due_on": s.due_on, "principal": s.principal, "interest": s.interest,
             "paid_principal": s.paid_principal, "paid_interest": s.paid_interest} for s in state.slots]
    return {**_loan_out(session, loan, today(settings)), "schedules": versions, "current": paid}


@router.get("/loans/{loan_id}/split", response_model=SplitOut)
def loan_split(loan_id: str, amount: int, day: date | None = None, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings)) -> dict:
    """`split_repayment`: overdue first, then interest due, then principal; beyond that is excess."""
    _mine(session, get_loan(session, loan_id))
    if amount < 0:
        fail("loan_terms", "loan_terms", 422)
    return asdict(split_repayment(session, loan_id, amount, day or today(settings)))


@router.get("/loans/{loan_id}/overdue", response_model=OverdueOut)
def loan_overdue(loan_id: str, day: date | None = None, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings)) -> dict:
    """`overdue_of`: days late, amount and bucket (on time, 1-30, 31-90, over 90)."""
    loan = get_loan(session, loan_id)
    _mine(session, loan)
    state = member_loans(session, loan.group_id, loan.member_id).by_id(loan.id)
    return asdict(overdue_in(state.live_slots(), day or today(settings)))


@router.post("/loans/{loan_id}/reschedule", response_model=ProposalOut)
def reschedule(loan_id: str, body: RescheduleIn, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> ProposalOut:
    """`reschedule`: new terms for what she owes, for two office bearers to sign."""
    _mine(session, get_loan(session, loan_id))
    p = propose_reschedule(session, loan_id, months=body.months, moratorium_months=body.moratorium_months,
                           method=body.method, frequency=body.frequency, reason=body.reason, requested_by=person.id,
                           meeting_id=body.meeting_id, today=today(settings))
    out = proposal_out(session, p)
    session.commit()
    return out


@router.post("/loans/{loan_id}/close", response_model=LoanOut)
def close(loan_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)) -> dict:
    """`close_loan`: only when its principal and every instalment due are paid."""
    loan = get_loan(session, loan_id)
    _mine(session, loan)
    out = _loan_out(session, close_loan(session, loan_id, today(settings)), today(settings))
    session.commit()
    return out


@router.post("/loans/{loan_id}/write-off", response_model=ProposalOut)
def write_off(loan_id: str, body: WriteOffIn, session: Session = Depends(get_session),
              settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> ProposalOut:
    """`write_off`: the group's resolution, for all three office bearers to sign."""
    _mine(session, get_loan(session, loan_id))
    p = propose_write_off(session, loan_id, resolution=body.resolution, requested_by=person.id,
                          meeting_id=body.meeting_id, today=today(settings))
    out = proposal_out(session, p)
    session.commit()
    return out


# ---- The group's own loans --------------------------------------------------------------------

@router.get("/group-loans", response_model=list[GroupLoanOut])
def list_group_loans(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.exec(select(GroupLoan).where(GroupLoan.group_id == the_group(session).id)
                        .order_by(GroupLoan.created_at)).all()
    return [r.model_dump() for r in rows]


@router.get("/group-loans/dues", response_model=GroupDuesOut)
def dues(day: date | None = None, session: Session = Depends(get_session),
         settings: Settings = Depends(get_settings)) -> dict:
    """`group_dues`: the demand by lender."""
    return group_dues(session, the_group(session).id, day or today(settings))


@router.get("/group-loans/subvention", response_model=SubventionOut)
def subvention(start: date | None = None, end: date | None = None, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings)) -> dict:
    """`subvention_estimate`: labelled an estimate."""
    end = end or today(settings)
    return subvention_estimate(session, the_group(session).id, start or financial_year_start(end), end)


@router.post("/group-loans", response_model=GroupLoanLineOut)
def new_group_loan(body: GroupLoanIn, session: Session = Depends(get_session),
                   person: Person = Depends(current_person)) -> dict:
    """`record_group_borrowing`: LokOS "New Borrowings", read back before it counts."""
    meeting = the_meeting(session, body.meeting_id)
    if meeting.group_id != the_group(session).id:
        fail("needs_meeting", "approval_needs_meeting", 409)
    row = record_group_borrowing(session, meeting, **body.model_dump(exclude={"meeting_id"}), created_by=person.id)
    out = {"group_loan": row.model_dump(), "line": phrase(group_read_back(row))}
    session.commit()
    return out


@router.post("/group-loans/{group_loan_id}/answer", response_model=GroupLoanOut)
def answer_group_loan(group_loan_id: str, body: AnswerIn, session: Session = Depends(get_session),
                      person: Person = Depends(current_person)) -> dict:
    """"haan" posts the money in; "nahi" cancels."""
    row = get_group_loan(session, group_loan_id)
    _mine(session, row)
    out = confirm_group_borrowing(session, row, said=body.said, confirmed_by=person.id).model_dump()
    session.commit()
    return out


@router.post("/group-loans/{group_loan_id}/repayment", response_model=ProposalOut)
def repay(group_loan_id: str, body: GroupRepayIn, session: Session = Depends(get_session),
          settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> ProposalOut:
    """`repay_group_loan`: a proposal; the money moves when two office bearers have signed."""
    _mine(session, get_group_loan(session, group_loan_id))
    p = repay_group_loan(session, group_loan_id, amount=body.amount, mode=body.mode, interest=body.interest,
                         reference=body.reference, requested_by=person.id, meeting_id=body.meeting_id,
                         today=today(settings))
    out = proposal_out(session, p)
    session.commit()
    return out


@router.get("/group-loans/{group_loan_id}/cash-credit", response_model=CashCreditOut)
def cash_credit(group_loan_id: str, day: date | None = None, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings)) -> dict:
    """`cash_credit_status`: limit, drawing power, used, renewal."""
    _mine(session, get_group_loan(session, group_loan_id))
    return cash_credit_status(session, group_loan_id, day or today(settings))
