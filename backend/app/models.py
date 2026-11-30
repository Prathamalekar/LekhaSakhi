"""The six tables from the guide's "Money, data and records" section.

Every money column is an INTEGER with a CHECK that SQLite really stored a
whole, non-negative number, so even a bug elsewhere cannot save ₹100.5.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import CheckConstraint
from sqlmodel import Field, SQLModel


def _whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"typeof({column}) = 'integer' AND {column} >= 0",
                           name=f"{column}_whole_rupees")


def _optional_whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IS NULL OR (typeof({column}) = 'integer' AND {column} >= 0)",
                           name=f"{column}_whole_rupees")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Group(SQLModel, table=True):
    __tablename__ = "group"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("savings_per_meeting"), _whole_rupees("opening_earnings"))

    id: int | None = Field(default=None, primary_key=True)
    name: str
    savings_per_meeting: int
    interest_rate_percent_per_month: int
    meeting_frequency: str
    opening_earnings: int = 0  # interest + fines earned before using the app; the khata itself is computed


class Member(SQLModel, table=True):
    __tablename__ = "member"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("savings_total"), _whole_rupees("loan_principal"))

    id: int | None = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    name_roman: str
    name_devanagari: str
    aliases: str = "[]"  # JSON list of other spellings the recogniser produces
    savings_total: int
    loan_principal: int


class Meeting(SQLModel, table=True):
    __tablename__ = "meeting"  # type: ignore[assignment]
    __table_args__ = (_optional_whole_rupees("expected_cash"), _optional_whole_rupees("counted_cash"))

    id: int | None = Field(default=None, primary_key=True)
    group_id: int = Field(foreign_key="group.id", index=True)
    date: date  # India time (TZ=Asia/Kolkata)
    status: str = "open"  # open | closed
    expected_cash: int | None = None
    counted_cash: int | None = None


class Attendance(SQLModel, table=True):
    __tablename__ = "attendance"  # type: ignore[assignment]

    meeting_id: int = Field(foreign_key="meeting.id", primary_key=True)
    member_id: int = Field(foreign_key="member.id", primary_key=True)
    present: bool = True


class Transaction(SQLModel, table=True):
    __tablename__ = "transaction"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("amount"),)

    id: int | None = Field(default=None, primary_key=True)
    meeting_id: int = Field(foreign_key="meeting.id", index=True)
    member_id: int = Field(foreign_key="member.id", index=True)
    type: str    # savings | interest | principal | fine
    amount: int
    status: str = "pending"  # pending | confirmed | corrected
    transcript: str | None = None
    alternatives: str | None = None  # JSON list of {text, confidence}
    confidence: float | None = None  # recogniser confidence, not money
    source: str = "browser"  # browser | sarvam | vosk | keypad
    created_at: datetime = Field(default_factory=_now)


class Event(SQLModel, table=True):
    """Append-only history. db.py adds triggers that refuse UPDATE and DELETE."""
    __tablename__ = "event"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    meeting_id: int | None = Field(default=None, foreign_key="meeting.id", index=True)
    member_id: int | None = Field(default=None, foreign_key="member.id")
    kind: str  # heard | understood | read_back | confirmed | rejected | corrected | cash_counted
    detail: str = "{}"  # JSON
    created_at: datetime = Field(default_factory=_now)


class Utterance(SQLModel, table=True):
    """Every transcript from the meeting: payment turns, discussion, the closing question. Never audio."""
    __tablename__ = "utterance"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    meeting_id: int = Field(foreign_key="meeting.id", index=True)
    seq: int  # the u-number within the meeting: u1, u2, ...
    kind: str  # payment_turn | discussion | closing_question
    member_id: int | None = Field(default=None, foreign_key="member.id")
    text: str
    alternatives: str = "[]"  # JSON list of the other guesses; kept for checking, not sent to Gemini
    confidence: float | None = None
    spoken_at: datetime = Field(default_factory=_now)
    source: str = "browser"


class MeetingNotes(SQLModel, table=True):
    """One version of a meeting's notes. An approved version is never edited; a change makes a new version."""
    __tablename__ = "meeting_notes"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    meeting_id: int = Field(foreign_key="meeting.id", index=True)
    version: int
    status: str = "draft"  # draft | approved | superseded
    drafted_by: str  # the Gemini model id, or "template"
    prompt_version: str
    schema_version: str
    notes_json: str  # the full MeetingNotes
    created_at: datetime = Field(default_factory=_now)
    approved_at: datetime | None = None


class Action(SQLModel, table=True):
    """A fund action LekhaSakhi proposed by voice: loan, withdrawal or deposit. Applied only after "haan"."""
    __tablename__ = "action"  # type: ignore[assignment]
    __table_args__ = (_whole_rupees("amount"),)

    id: int | None = Field(default=None, primary_key=True)
    meeting_id: int | None = Field(default=None, foreign_key="meeting.id", index=True)
    member_id: int = Field(foreign_key="member.id", index=True)
    kind: str            # loan | withdrawal | deposit
    amount: int
    status: str = "pending"   # pending | confirmed | cancelled
    question: str = ""        # what was said
    created_at: datetime = Field(default_factory=_now)
    decided_at: datetime | None = None
