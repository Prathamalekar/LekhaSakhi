"""The loans sub-ledger. The books (ledger) hold the money: one loan:<member> account per member
and borrowing:<lender> per lender. These tables say which loan the money belongs to and what is
due when. Nothing here moves money; only the approvals executors and a "haan" post to the books.

    loan_request        a member's request, in LokOS's fields; appraised, then decided by the group
    loan                one loan paid out from an approved proposal
    loan_schedule       a loan's terms from a date: version 1 at disbursement, one more per reschedule
    loan_instalment     each instalment of a schedule: due date, principal, interest
    group_loan          money the group borrowed (LokOS "New Borrowings"): VO, CLF or bank
    group_loan_payment  each repayment of a group loan, made by an approved proposal

Schedules, instalments and payments are append-only: a reschedule adds a version and the old one
stays. Which instalment a payment paid is worked out again from the books each time
(loans.repayment), so the sub-ledger can always be rebuilt from the journal.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now


def _id():
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, index: bool = False, optional: bool = False):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index, max_length=ID_LENGTH)


def _plain_id():
    return Field(default=None, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


class LoanRequest(SQLModel, table=True):
    """LokOS "Loan request": member, amount, period, category, purpose, validity date.

        draft ──"haan"──▶ requested ──appraise──▶ appraised ──group decides──▶ approved | declined
          └─"nahi"─▶ cancelled        (not decided by its validity date: lapsed)
        approved ──propose_disbursement──▶ proposed ──executor──▶ disbursed
    """
    __tablename__ = "loan_request"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="loan_request_amount_positive"),
                      CheckConstraint("period_months > 0", name="loan_request_period_positive"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    member_id: str = _ref("member", index=True)
    amount: int = Field(sa_type=WholeRupees())
    purpose: str                        # as she said it
    category: str = "income"            # LokOS loan category: income | consumption | emergency | education | health | housing | other
    period_months: int
    valid_until: date                   # not decided by then, it lapses
    utterance: str = ""                 # what was heard, for the record
    status: str = "draft"
    appraisal: str = ""                 # canonical JSON of the last appraisal (`appraise`)
    decision_meeting_id: str | None = _ref("meeting", optional=True)
    votes_yes: int = 0
    votes_no: int = 0
    votes_abstain: int = 0
    proposal_id: str | None = _plain_id()
    loan_id: str | None = _plain_id()
    requested_by: str
    created_at: datetime = _stamp()
    decided_at: datetime | None = _optional_stamp()


class Loan(SQLModel, table=True):
    """One loan paid out: the approved proposal that allowed it and the journal entry that paid it."""
    __tablename__ = "loan"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="loan_amount_positive"),)

    id: str = _id()
    group_id: str = _ref("group", index=True)
    member_id: str = _ref("member", index=True)
    request_id: str | None = _ref("loan_request", optional=True)
    proposal_id: str = Field(max_length=ID_LENGTH, unique=True)
    entry_id: str = _ref("journal_entry")
    amount: int = Field(sa_type=WholeRupees())
    fund_source: str = "group_fund"     # LokOS fund source: group_fund | cif | rf | bank_loan | other
    paid_from: str = "cash"             # cash | bank
    disbursed_on: date
    status: str = "active"              # active | closed | written_off | reversed (its payment was undone)
    closed_on: date | None = None
    write_off_entry_id: str | None = _plain_id()
    created_at: datetime = _stamp()


class LoanSchedule(SQLModel, table=True):
    """A loan's terms from `starts_on`. Interest per instalment is balance x rate_num / (rate_den x
    instalments a month): a member's rate is whole percent a month (rate_den 100)."""
    __tablename__ = "loan_schedule"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("loan_id", "version", name="loan_schedule_version_unique"),
                      CheckConstraint("principal >= 0", name="loan_schedule_principal_whole_rupees"))

    id: str = _id()
    loan_id: str = _ref("loan", index=True)
    group_id: str = _ref("group")
    version: int
    after_seq: int                      # it governs payments in the group's journal after this entry
    starts_on: date
    principal: int = Field(sa_type=WholeRupees())
    carried_interest: int = Field(default=0, sa_type=WholeRupees())   # unpaid interest brought into instalment 1
    rate_num: int
    rate_den: int
    method: str                         # declining | flat
    frequency: str                      # monthly | fortnightly | weekly
    months: int
    moratorium_months: int = 0
    proposal_id: str | None = _plain_id()
    created_at: datetime = _stamp()


class LoanInstalment(SQLModel, table=True):
    __tablename__ = "loan_instalment"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("schedule_id", "number", name="loan_instalment_number_unique"),
                      CheckConstraint("principal >= 0 AND interest >= 0", name="loan_instalment_whole_rupees"))

    id: str = _id()
    schedule_id: str = _ref("loan_schedule", index=True)
    group_id: str = _ref("group")
    number: int
    due_on: date
    principal: int = Field(sa_type=WholeRupees())
    interest: int = Field(sa_type=WholeRupees())


class GroupLoan(SQLModel, table=True):
    """LokOS "New Borrowings": the group's own loan from its VO, CLF or bank.

        pending ──"haan"──▶ active ──repaid in full──▶ closed
          └─"nahi"─▶ cancelled
    """
    __tablename__ = "group_loan"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="group_loan_amount_positive"),
                      CheckConstraint("rate_bp_per_year >= 0", name="group_loan_rate"),
                      CheckConstraint("credit_limit >= 0 AND drawing_power >= 0", name="group_loan_limits"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    meeting_id: str = _ref("meeting")
    institution: str                    # VO | CLF | Bank
    lender_name: str = ""               # the VO, CLF or bank branch, as named
    account_last4: str = ""             # LokOS "SHG loan account number": only its last four digits
    loan_type: str                      # cif | rf | term | cash_credit | other
    fund_source: str = ""               # LokOS fund source, as the lender names it
    effective_on: date
    disbursed_on: date
    amount: int = Field(sa_type=WholeRupees())
    rate_bp_per_year: int               # interest, in hundredths of a percent a year (1150 = 11.5%)
    period_months: int
    moratorium_months: int = 0
    method: str = "declining"
    frequency: str = "monthly"
    credit_limit: int = Field(default=0, sa_type=WholeRupees())     # cash credit: the sanctioned limit
    drawing_power: int = Field(default=0, sa_type=WholeRupees())    # cash credit: what may be drawn now
    renewal_on: date | None = None      # cash credit: when the limit must be renewed
    mode: str = "cash"                  # where the money came in: cash | bank
    reference: str = ""
    status: str = "pending"
    entry_id: str | None = _plain_id()
    created_by: str
    created_at: datetime = _stamp()
    decided_at: datetime | None = _optional_stamp()


class GroupLoanPayment(SQLModel, table=True):
    __tablename__ = "group_loan_payment"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("principal >= 0 AND interest >= 0", name="group_loan_payment_whole_rupees"),)

    id: str = _id()
    group_id: str = _ref("group")
    group_loan_id: str = _ref("group_loan", index=True)
    proposal_id: str = Field(max_length=ID_LENGTH, unique=True)
    entry_id: str = _ref("journal_entry")
    principal: int = Field(sa_type=WholeRupees())
    interest: int = Field(sa_type=WholeRupees())
    mode: str
    reference: str = ""
    paid_on: date
    created_at: datetime = _stamp()
