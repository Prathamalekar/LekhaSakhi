"""The bank module's tables. The books (ledger) hold the money; these say what the bank says.

    bank_transaction      one deposit, withdrawal, transfer, charge or interest, as she said it
    bank_statement_line   one row from the bank: a passbook photo (read back first) or a statement file
    bank_task             something the treasurer must look at: a bank row the books do not have,
                          or a balance that differs from the books
    upi_request           a member asked to pay the group by UPI; the bank's credit is matched to it

Rows change status (pending, posted, matched, done); the journal entries they point to never change.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, UniqueConstraint, text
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


class BankTransaction(SQLModel, table=True):
    """LokOS "Bank transaction": account, type, amount, date, mode, reference.

        pending ──"haan"──▶ posted                (deposit, charge, interest)
           │       └──────▶ proposed ──approved──▶ posted   (withdrawal, transfer)
           └──"nahi"──▶ cancelled
    """
    __tablename__ = "bank_transaction"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="bank_transaction_amount_positive"),)

    id: str = _id()
    group_id: str = _ref("group", index=True)
    bank_account_id: str = _ref("bank_account", index=True)
    kind: str                           # deposit | withdrawal | transfer | charge | interest
    amount: int = Field(sa_type=WholeRupees())
    value_date: date                    # the day the bank did it
    mode: str = "cash"                  # cash | cheque | neft | rtgs | imps | upi | other
    reference: str = ""
    cheque_no: str = ""
    to_account_id: str | None = _ref("bank_account", optional=True)   # a transfer's other account
    meeting_id: str | None = _ref("meeting", optional=True)
    status: str = "pending"
    entry_id: str | None = _plain_id()
    proposal_id: str | None = _plain_id()
    created_by: str
    created_at: datetime = _stamp()
    decided_at: datetime | None = _optional_stamp()


class BankStatementLine(SQLModel, table=True):
    """One row of what the bank says. A passbook row is a `candidate` until she hears it and says
    "haan"; a statement file's rows are `open` at once. A matched row names its journal entry."""
    __tablename__ = "bank_statement_line"  # type: ignore[assignment]
    __table_args__ = (
        CheckConstraint("amount > 0", name="bank_statement_line_amount_positive"),
        CheckConstraint("direction IN ('in', 'out', '')", name="bank_statement_line_direction"),
        UniqueConstraint("bank_account_id", "fingerprint", name="bank_statement_line_once"),
        Index("bank_statement_line_one_match", "bank_account_id", "entry_id", unique=True,
              postgresql_where=text("entry_id IS NOT NULL")),
    )

    id: str = _id()
    group_id: str = _ref("group", index=True)
    bank_account_id: str = _ref("bank_account", index=True)
    source: str                         # passbook | statement
    value_date: date
    narration: str = ""
    reference: str = ""
    cheque_no: str = ""
    direction: str = ""                 # in | out; "" only while a passbook row waits for her to say which
    amount: int = Field(sa_type=WholeRupees())
    balance: int | None = None          # the bank's running balance, when the row shows it
    paise_rounded: bool = False         # the bank showed paise; rounded half up to whole rupees
    fingerprint: str                    # the same row imported twice is stored once
    status: str = "open"                # candidate | open | matched | discarded
    entry_id: str | None = _plain_id()
    matched_at: datetime | None = _optional_stamp()
    created_by: str
    created_at: datetime = _stamp()


class BankTask(SQLModel, table=True):
    """For the treasurer: a bank row the books do not have, or a balance that differs."""
    __tablename__ = "bank_task"  # type: ignore[assignment]
    __table_args__ = (
        Index("bank_task_one_per_line", "statement_line_id", unique=True,
              postgresql_where=text("status = 'open' AND statement_line_id IS NOT NULL")),
        Index("bank_task_one_balance", "bank_account_id", unique=True,
              postgresql_where=text("status = 'open' AND kind = 'balance_difference'")),
    )

    id: str = _id()
    group_id: str = _ref("group", index=True)
    bank_account_id: str = _ref("bank_account", index=True)
    kind: str                           # unmatched_line | balance_difference
    statement_line_id: str | None = _plain_id()
    difference: int = 0                 # bank less books, for a balance difference
    raised_on: date
    status: str = "open"                # open | done
    assigned_to: str | None = _plain_id()   # the treasurer, when the group has one
    note: str = ""
    created_at: datetime = _stamp()
    done_at: datetime | None = _optional_stamp()
    done_by: str | None = _plain_id()


class UpiRequest(SQLModel, table=True):
    """A member pays the group by UPI.

        open ──match_upi_credit──▶ heard ──her "haan"──▶ paid
                                     └──"nahi"──▶ open again
    """
    __tablename__ = "upi_request"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="upi_request_amount_positive"),)

    id: str = _id()
    group_id: str = _ref("group", index=True)
    bank_account_id: str = _ref("bank_account")
    member_id: str = _ref("member", index=True)
    amount: int = Field(sa_type=WholeRupees())
    purpose: str = "savings"            # savings | repayment
    status: str = "open"
    statement_line_id: str | None = _plain_id()
    entry_id: str | None = _plain_id()
    created_by: str
    created_at: datetime = _stamp()
    paid_at: datetime | None = _optional_stamp()
