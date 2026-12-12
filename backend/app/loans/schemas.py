"""loans' response shapes: products, requests and their appraisal, the Micro Credit Plan, a
member's loans with their schedules, and the group's own loans. Made from loans' own classes
(core.shapes), so a field added to a table shows in the API's types."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from ..core.shapes import model_of
from ..ledger.engine import RepaymentSplit
from ..schemas import PhraseOut
from .group_loans import GroupDue
from .models import GroupLoan, Loan, LoanInstalment, LoanRequest, LoanSchedule
from .repayment import Overdue
from .requests import PlanRow
from .schedule import Instalment


class RateOut(BaseModel):
    percent_per_month: int | None = None        # a member's loan from the group (the bylaws)
    bp_per_year: int | None = None              # the group's own loan from a lender


class ProductOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    product: str                                # internal | vo_cif | vo_rf | bank_term | cash_credit | other
    lender: str
    lender_name: str | None = None
    for_: str = Field(alias="for")              # members | group
    group_loan_id: str | None = None
    rate: RateOut
    longest_months: int
    interest_method: str
    frequency: str
    moratorium_months: int
    max_loan: int | None = None
    multiple_of_savings: int | None = None
    source: str                                 # bylaws | lender


class CheckOut(BaseModel):
    key: str
    ok: bool | None                             # None: said for the group to weigh, or not checked
    value: int | None
    limit: int | None
    speak: str
    show: str


class AppraisalOut(BaseModel):
    request_id: str
    amount: int
    problems: list[str]
    checks: list[CheckOut]


LoanRequestOut = model_of("LoanRequestOut", LoanRequest, exclude=("appraisal", "utterance"),
                          appraisal=(AppraisalOut | None, None))


class LoanRequestLineOut(BaseModel):
    request: LoanRequestOut                     # type: ignore[valid-type]
    line: PhraseOut


class CreditPlanOut(BaseModel):
    rows: list[PlanRow]
    by_category: dict[str, int]
    total: int
    fund_available: int
    gap: int


ScheduleRowOut = model_of("ScheduleRowOut", Instalment, total=int)


class SchedulePreviewOut(BaseModel):
    instalments: list[ScheduleRowOut]           # type: ignore[valid-type]
    principal: int
    interest: int
    total: int


OverdueOut = model_of("OverdueOut", Overdue)
SplitOut = model_of("SplitOut", RepaymentSplit)
LoanOut = model_of("LoanOut", Loan, outstanding=int, overdue=OverdueOut, schedule_version=int | None)
InstalmentOut = model_of("InstalmentOut", LoanInstalment)
ScheduleVersionOut = model_of("ScheduleVersionOut", LoanSchedule,
                              instalments=list[InstalmentOut])  # type: ignore[valid-type]


class PaidInstalmentOut(BaseModel):
    number: int
    due_on: date
    principal: int
    interest: int
    paid_principal: int
    paid_interest: int


LoanDetailOut = model_of("LoanDetailOut", Loan, outstanding=int, overdue=OverdueOut, schedule_version=int | None,
                         schedules=list[ScheduleVersionOut],  # type: ignore[valid-type]
                         current=list[PaidInstalmentOut])

GroupLoanOut = model_of("GroupLoanOut", GroupLoan)


class GroupLoanLineOut(BaseModel):
    group_loan: GroupLoanOut                    # type: ignore[valid-type]
    line: PhraseOut


GroupDueOut = model_of("GroupDueOut", GroupDue, total_due=int)


class GroupDuesOut(BaseModel):
    day: date
    loans: list[GroupDueOut]                    # type: ignore[valid-type]
    by_lender: dict[str, int]
    total: int


class SubventionRowOut(BaseModel):
    group_loan_id: str
    lender_name: str
    rate_bp_per_year: int
    interest_paid: int
    prompt: bool                                # repaid on time: no overdue at the period's end
    estimate: int


class SubventionOut(BaseModel):
    label: str                                  # always "estimate"
    start: date
    end: date
    loans: list[SubventionRowOut]
    total: int
    note: str


class CashCreditOut(BaseModel):
    group_loan_id: str
    limit: int
    drawing_power: int
    used: int
    available: int
    renewal_on: date | None
    days_to_renewal: int | None
    renewal_due: bool
