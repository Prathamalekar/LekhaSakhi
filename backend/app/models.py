"""Today's tables. They split by module in the next stage (see docs/PRODUCT_SPEC.md).

The tables themselves are created only by the Alembic migrations in backend/migrations;
these classes must match them (tests/core/test_migrations.py checks it).

Ids are ULIDs (app.core.ids). Every money column is an INTEGER of type WholeRupees, which
refuses anything but a whole, non-negative int before it reaches the database, plus a CHECK in
the database that it is not negative, so even a bug elsewhere cannot save ₹100.5 or -₹100.
Every time is stored with its time zone.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from .core.ids import ID_LENGTH, new_id
from .core.money import WholeRupees
from .core.time import now


def _whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} >= 0", name=f"{column}_whole_rupees")


def _optional_whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IS NULL OR {column} >= 0", name=f"{column}_whole_rupees")


def _money(default: int | None = None):
    """A whole-rupee column (see core.money.WholeRupees)."""
    return Field(default=... if default is None else default, sa_type=WholeRupees())


def _optional_money():
    return Field(default=None, sa_type=WholeRupees())


def _id() -> str:
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, index: bool = False, optional: bool = False, primary_key: bool = False):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index,
                 primary_key=primary_key, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


class Group(SQLModel, table=True):
    __tablename__ = "group"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("savings_per_meeting"), _whole_rupees("opening_earnings"))

    id: str = _id()
    name: str
    savings_per_meeting: int = _money()
    interest_rate_percent_per_month: int
    meeting_frequency: str
    opening_earnings: int = _money(0)  # interest + fines earned before using the app; the khata itself is computed


class Member(SQLModel, table=True):
    __tablename__ = "member"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("savings_total"), _whole_rupees("loan_principal"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    name_roman: str
    name_devanagari: str
    aliases: str = "[]"  # JSON list of other spellings the recogniser produces
    savings_total: int = _money()
    loan_principal: int = _money()


class Meeting(SQLModel, table=True):
    __tablename__ = "meeting"  # type: ignore[assignment]
    __table_args__ = (_optional_whole_rupees("expected_cash"), _optional_whole_rupees("counted_cash"))

    id: str = _id()
    group_id: str = _ref("group", index=True)
    date: date  # India time (TZ=Asia/Kolkata)
    status: str = "open"  # open | closed
    expected_cash: int | None = _optional_money()
    counted_cash: int | None = _optional_money()


class Attendance(SQLModel, table=True):
    __tablename__ = "attendance"  # type: ignore[assignment]

    meeting_id: str = _ref("meeting", primary_key=True)
    member_id: str = _ref("member", primary_key=True)
    present: bool = True


class Transaction(SQLModel, table=True):
    __tablename__ = "transaction"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("amount"),)

    id: str = _id()
    meeting_id: str = _ref("meeting", index=True)
    member_id: str = _ref("member", index=True)
    type: str    # savings | interest | principal | fine
    amount: int = _money()
    status: str = "pending"  # pending | confirmed | corrected
    transcript: str | None = None
    alternatives: str | None = None  # JSON list of {text, confidence}
    confidence: float | None = None  # recogniser confidence, not money
    source: str = "browser"  # browser | sarvam | vosk | keypad
    created_at: datetime = _stamp()


class Event(SQLModel, table=True):
    """Append-only history. A trigger in the first migration refuses UPDATE and DELETE."""
    __tablename__ = "event"  # type: ignore[assignment]

    id: str = _id()
    meeting_id: str | None = _ref("meeting", index=True, optional=True)
    member_id: str | None = _ref("member", optional=True)
    kind: str  # heard | understood | read_back | confirmed | rejected | corrected | cash_counted
    detail: str = "{}"  # JSON
    created_at: datetime = _stamp()


class Utterance(SQLModel, table=True):
    """Every transcript from the meeting: payment turns, discussion, the closing question. Never audio."""
    __tablename__ = "utterance"  # type: ignore[assignment]

    id: str = _id()
    meeting_id: str = _ref("meeting", index=True)
    seq: int  # the u-number within the meeting: u1, u2, ...
    kind: str  # payment_turn | discussion | closing_question
    member_id: str | None = _ref("member", optional=True)
    text: str
    alternatives: str = "[]"  # JSON list of the other guesses; kept for checking, not sent to Gemini
    confidence: float | None = None
    spoken_at: datetime = _stamp()
    source: str = "browser"


class MeetingNotes(SQLModel, table=True):
    """One version of a meeting's notes. An approved version is never edited; a change makes a new version."""
    __tablename__ = "meeting_notes"  # type: ignore[assignment]

    id: str = _id()
    meeting_id: str = _ref("meeting", index=True)
    version: int
    status: str = "draft"  # draft | approved | superseded
    drafted_by: str  # the Gemini model id, or "template"
    prompt_version: str
    schema_version: str
    notes_json: str  # the full MeetingNotes
    created_at: datetime = _stamp()
    approved_at: datetime | None = _optional_stamp()


class Action(SQLModel, table=True):
    """A fund action LekhaSakhi proposed by voice: loan, withdrawal or deposit. Applied only after "haan"."""
    __tablename__ = "action"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("amount"),)

    id: str = _id()
    meeting_id: str | None = _ref("meeting", index=True, optional=True)
    member_id: str = _ref("member", index=True)
    kind: str            # loan | withdrawal | deposit
    amount: int = _money()
    status: str = "pending"   # pending | confirmed | cancelled
    question: str = ""        # what was said
    created_at: datetime = _stamp()
    decided_at: datetime | None = _optional_stamp()


# Every module's tables, registered on the same metadata so Alembic and the tests see them all.
from .identity import models as _identity_models  # noqa: E402,F401
