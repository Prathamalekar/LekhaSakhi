"""Today's tables. They split by module (see docs/PRODUCT_SPEC.md): Group and Member moved to
registry.models, Meeting and Attendance to meetings.models; both are re-exported here.

The tables themselves are created only by the Alembic migrations in backend/migrations;
these classes must match them (tests/core/test_migrations.py checks it).

Ids are ULIDs (app.core.ids). Every money column is an INTEGER of type WholeRupees, which
refuses anything but a whole, non-negative int before it reaches the database, plus a CHECK in
the database that it is not negative, so even a bug elsewhere cannot save ₹100.5 or -₹100.
Every time is stored with its time zone.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from .core.ids import ID_LENGTH, new_id
from .core.money import WholeRupees
from .core.time import now
from .registry.models import Group, Member  # noqa: F401  (registry owns the profiles; re-exported)
from .meetings.models import Attendance, Meeting  # noqa: F401  (meetings owns them; re-exported)


def _whole_rupees(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} >= 0", name=f"{column}_whole_rupees")


def _money(default: int | None = None):
    """A whole-rupee column (see core.money.WholeRupees)."""
    return Field(default=... if default is None else default, sa_type=WholeRupees())


def _id() -> str:
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, index: bool = False, optional: bool = False, primary_key: bool = False):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index,
                 primary_key=primary_key, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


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
    source: str = "browser"  # browser | server | sarvam | wispr | keypad (vosk in older rows)
    entry_id: str | None = _ref("journal_entry", optional=True)  # the ledger entry her "haan" posted
    turn_id: str | None = _ref("turn", index=True, optional=True)  # the turn it was said in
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


# Every module's tables, registered on the same metadata so Alembic and the tests see them all.
from .identity import models as _identity_models  # noqa: E402,F401
from .ledger import models as _ledger_models  # noqa: E402,F401
from .approvals import models as _approvals_models  # noqa: E402,F401
from .loans import models as _loans_models  # noqa: E402,F401
from .bank import models as _bank_models  # noqa: E402,F401
from .core import idempotency as _idempotency  # noqa: E402,F401  (safe retries)
from .sync import models as _sync_models  # noqa: E402,F401
from .sync import feed as _sync_feed  # noqa: E402,F401  (the change feed's listeners)
from .trust import models as _trust_models  # noqa: E402,F401
from .jobs import models as _jobs_models  # noqa: E402,F401
from .notify import models as _notify_models  # noqa: E402,F401
from .planner import models as _planner_models  # noqa: E402,F401
from .livelihoods import models as _livelihood_models  # noqa: E402,F401
from .federation import models as _federation_models  # noqa: E402,F401
