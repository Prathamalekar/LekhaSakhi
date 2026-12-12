"""The books: accounts, journal entries and their postings. The only place money is recorded.

Every rupee that moves is one journal entry of two or more postings whose debits equal their
credits. Entries are numbered per group (seq 1, 2, 3, ...) and each carries the hash of the one
before it, so changing, removing or reordering any stored entry breaks the chain
(ledger.chain.verify_chain). journal_entry and posting are append-only: a database trigger
refuses UPDATE and DELETE, and a mistake is fixed by a reversing entry.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now

# Account kinds and which side increases them.
ASSET, LIABILITY, INCOME, EXPENSE, EQUITY = "asset", "liability", "income", "expense", "equity"
DEBIT_NORMAL = frozenset({ASSET, EXPENSE})


def _id():
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, optional: bool = False, index: bool = True):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index, max_length=ID_LENGTH)


class Account(SQLModel, table=True):
    """One account of one group. Its code, kind and owner never change (a trigger refuses it)."""
    __tablename__ = "account"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "code", name="account_code_unique"),)

    id: str = _id()
    group_id: str = _ref("group")
    code: str                         # cash | income:interest | savings:compulsory:<member> | loan:<member> | ...
    kind: str                         # asset | liability | income | expense | equity
    head: str                         # cash | savings | loan | interest_income | fine_income | earnings
    member_id: str | None = _ref("member", optional=True, index=False)
    savings_type: str | None = None   # compulsory (voluntary and state types come with the registry's bylaws)
    name: str
    opened_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    closed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class JournalEntry(SQLModel, table=True):
    """One balanced movement of money, chained to the group's previous entry by hash."""
    __tablename__ = "journal_entry"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "seq", name="journal_entry_seq_unique"),
                      UniqueConstraint("group_id", "idempotency_key", name="journal_entry_key_unique"))

    id: str = _id()
    group_id: str = _ref("group")
    seq: int                          # 1, 2, 3, ... within the group
    idempotency_key: str              # one entry per key: a retried request posts nothing new
    kind: str                         # opening | turn | loan | withdrawal | deposit | reversal | adjustment
    narration: str = ""
    meeting_id: str | None = _ref("meeting", optional=True)
    member_id: str | None = _ref("member", optional=True, index=False)
    proposal_id: str | None = Field(default=None, max_length=ID_LENGTH)   # the approval that allowed it
    reverses_id: str | None = Field(default=None, max_length=ID_LENGTH)   # the entry this one undoes
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    prev_hash: str                    # the previous entry's hash; 64 zeros for the first
    hash: str                         # sha256 of this entry's canonical JSON (ledger.chain.entry_hash)


class Posting(SQLModel, table=True):
    """One line of an entry: a debit or a credit of whole rupees to one account."""
    __tablename__ = "posting"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("debit >= 0", name="debit_whole_rupees"),
                      CheckConstraint("credit >= 0", name="credit_whole_rupees"),
                      CheckConstraint("(debit = 0) <> (credit = 0)", name="posting_one_side"),
                      UniqueConstraint("entry_id", "line", name="posting_line_unique"))

    id: str = _id()
    entry_id: str = _ref("journal_entry")
    line: int                         # 1, 2, 3, ... within the entry
    account_id: str = _ref("account")
    debit: int = Field(default=0, sa_type=WholeRupees())
    credit: int = Field(default=0, sa_type=WholeRupees())


class Seal(SQLModel, table=True):
    """A meeting, locked: its totals, the books' last hash and the approved notes' hash, signed by
    the office bearers (the proposal's signatures). Seals chain to each other like entries do."""
    __tablename__ = "seal"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "seq", name="seal_seq_unique"),
                      UniqueConstraint("meeting_id", name="seal_one_per_meeting"))

    id: str = _id()
    group_id: str = _ref("group")
    meeting_id: str = _ref("meeting", index=False)
    seq: int                          # 1, 2, 3, ... within the group
    payload: str                      # canonical JSON (ledger.seals.seal_payload)
    payload_hash: str                 # sha256 of payload
    prev_seal_hash: str               # the previous seal's payload_hash; 64 zeros for the first
    proposal_id: str = Field(max_length=ID_LENGTH)   # the meeting_seal proposal whose signatures seal it
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class Period(SQLModel, table=True):
    """A month or a financial year, closed (`close_period`): nothing can be posted inside it again.
    It keeps the books' head at closing and the statements as they stood, with their hash."""
    __tablename__ = "ledger_period"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "kind", "start", name="ledger_period_unique"),
                      CheckConstraint("start <= \"end\"", name="ledger_period_dates"))

    id: str = _id()
    group_id: str = _ref("group")
    kind: str                         # month | year (April to March)
    start: date
    end: date
    last_entry_seq: int
    last_entry_hash: str
    statements: str                   # canonical JSON: trial balance, R&P, I&E, balance sheet
    statements_hash: str
    closing_entry_id: str | None = Field(default=None, max_length=ID_LENGTH)   # a year's transfer to surplus
    closed_by: str
    closed_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class DailyFingerprint(SQLModel, table=True):
    """`daily_fingerprint`: one Merkle root over every seal made that day, in every group. Holds
    only hashes, so it can be sent to federations and published."""
    __tablename__ = "daily_fingerprint"  # type: ignore[assignment]

    id: str = _id()
    day: date = Field(unique=True)
    root: str
    seal_count: int
    leaves: str                       # JSON list of the seals' payload hashes, in order
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
