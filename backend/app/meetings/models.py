"""The meetings module's tables: meetings, attendance, turns, group transactions, practice meetings.

Meeting and Attendance mirror LokOS (meeting number, date, type Regular or Cut-off; present or
absent) plus our own fields. The tables are created only by the Alembic migrations; these classes
must match them. Money columns are whole rupees (core.money.WholeRupees) with a CHECK in the
database; the closing balances are the books' own figures and may be below zero.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, text
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now


def _id() -> str:
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, index: bool = False, optional: bool = False, primary_key: bool = False):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index,
                 primary_key=primary_key, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


def _optional_whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IS NULL OR {column} >= 0", name=f"{column}_whole_rupees")


class Meeting(SQLModel, table=True):
    __tablename__ = "meeting"  # type: ignore[assignment]
    __table_args__ = (_optional_whole_rupees("expected_cash"), _optional_whole_rupees("counted_cash"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    number: int = 1  # 1, 2, 3, ... within the group (LokOS's meeting number)
    type: str = "regular"  # regular | cutoff (LokOS's meeting types)
    date: date  # India time (TZ=Asia/Kolkata)
    # opening (waiting for the office bearers) | open | closed (money part over) | sealed
    status: str = "opening"
    verified: bool = False  # opened by three office bearers' fingerprints
    opening_reason: str = ""  # why it opened with two, as said
    device_id: str | None = _ref("device", optional=True)  # the phone that recorded it, when signed in
    expected_cash: int | None = Field(default=None, sa_type=WholeRupees())
    counted_cash: int | None = Field(default=None, sa_type=WholeRupees())
    note_counts: str = "{}"  # JSON: {"500": 3, "100": 2, "coins": 40}, from the note counter
    cash_reason: str = ""  # why the count differs, as said
    closing_cash: int | None = None  # the books' cash box balance when the money part closed
    closing_bank: int | None = None  # the books' bank balance then
    opened_at: datetime | None = _optional_stamp()
    closed_at: datetime | None = _optional_stamp()
    sealed_at: datetime | None = _optional_stamp()


class Attendance(SQLModel, table=True):
    """LokOS's present or absent, plus a reason, late, and who brought her money if she was away."""
    __tablename__ = "attendance"  # type: ignore[assignment]

    meeting_id: str = _ref("meeting", primary_key=True)
    member_id: str = _ref("member", primary_key=True)
    present: bool = True
    late: bool = False
    reason: str = ""  # why absent or late, as said
    paid_by_member_id: str | None = _ref("member", optional=True)  # she was away; this member paid for her
    marked_by: str | None = None
    marked_at: datetime | None = _optional_stamp()


class Turn(SQLModel, table=True):
    """One member's turn: hear, read back, "haan". One active turn per device at a time.

        active ──"haan"──▶ done
          └──another turn starts on the device, or the meeting closes──▶ left
    """
    __tablename__ = "turn"  # type: ignore[assignment]
    __table_args__ = (Index("turn_one_active_per_device", "device", unique=True,
                            postgresql_where=text("status = 'active'")),)

    id: str = _id()
    meeting_id: str = _ref("meeting", index=True)
    member_id: str = _ref("member")
    device: str  # the phone's device id, or "web:<person id>" for the browser
    status: str = "active"  # active | done | left
    paid_by_member_id: str | None = _ref("member", optional=True)  # another member brought her money
    started_by: str
    started_at: datetime = _stamp()
    ended_at: datetime | None = _optional_stamp()
    # The server referee (meetings.referee): when the server's own reading of a synced turn's words
    # differs from the amounts the phone recorded. The phone's amounts stand (her "haan" was to
    # them); a bookkeeper or office bearer checks and clears the mark.
    recheck: str | None = None              # amounts_differ | not_understood
    recheck_heard: str | None = None        # JSON: what the server read
    recheck_cleared_by: str | None = None
    recheck_cleared_at: datetime | None = _optional_stamp()
    recheck_note: str | None = None


class GroupTransaction(SQLModel, table=True):
    """A bank deposit or withdrawal, a VO repayment, an expense, a grant or another receipt.

        pending ──"haan"──▶ posted (money in)  |  proposed ──office bearers──▶ posted (money out)
          └──"nahi", or the meeting closes──▶ cancelled
    """
    __tablename__ = "group_transaction"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="group_transaction_amount_positive"),
                      CheckConstraint("interest >= 0", name="group_transaction_interest_whole_rupees"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    meeting_id: str = _ref("meeting", index=True)
    kind: str  # bank_deposit | bank_withdrawal | vo_repayment | expense | grant | other_receipt
    amount: int = Field(sa_type=WholeRupees())  # the whole amount, interest included
    interest: int = Field(default=0, sa_type=WholeRupees())  # a VO repayment's interest part
    mode: str = "cash"  # cash | bank | online (LokOS's modes)
    institution: str = ""  # VO | CLF | SRLM | Bank | Others (LokOS's list), when there is one
    reference: str = ""  # cheque or transaction number
    purpose: str = ""  # what the expense, grant or receipt was for, as said
    status: str = "pending"  # pending | posted | proposed | cancelled
    entry_id: str | None = _ref("journal_entry", optional=True)
    proposal_id: str | None = _ref("proposal", optional=True)
    created_by: str
    created_at: datetime = _stamp()
    decided_at: datetime | None = _optional_stamp()


class PracticeMeeting(SQLModel, table=True):
    """Training on a copy of the group's balances. Never reaches the ledger, approvals or LokOS."""
    __tablename__ = "practice_meeting"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group", index=True)
    status: str = "open"  # open | ended
    state: str  # JSON: the copied members, rules, turns and the one waiting for "haan"
    started_by: str
    started_at: datetime = _stamp()
    ended_at: datetime | None = _optional_stamp()
