"""planner's tables: her goals, and the schemes she joined.

A goal is drafted from her words, read back, and kept only after her "haan" (draft, then active).
Progress is her voluntary savings in the books, shared across her active goals oldest first: a goal
moves no money of its own.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now

DRAFT, ACTIVE, DONE, CANCELLED, REPLACED = "draft", "active", "done", "cancelled", "replaced"
GOAL_KINDS = ("education", "house", "animal", "emergency", "scheme_premium", "sip", "business", "health", "wedding", "other")


class Goal(SQLModel, table=True):
    __tablename__ = "planner_goal"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="planner_goal_amount_positive"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    kind: str                               # one of GOAL_KINDS
    title: str                              # her words, short ("beti ki padhai")
    amount: int = Field(sa_type=WholeRupees())   # whole rupees
    target_date: date
    status: str = DRAFT                     # draft | active | done | cancelled | replaced
    utterance: str = ""                     # what she said, for the read-back's record
    version: int = 1
    replaces: str | None = Field(default=None, max_length=ID_LENGTH)   # the goal this version changes
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class Enrolment(SQLModel, table=True):
    """A scheme she is joining or joined (LokOS's insurance type and validity follow from it)."""
    __tablename__ = "planner_enrolment"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount IS NULL OR amount >= 0", name="planner_enrolment_amount"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    scheme: str                             # a file name in planner/schemes/
    status: str = "interested"              # interested | applied | active | stopped
    amount: int | None = Field(default=None, sa_type=WholeRupees())   # what she pays each period, if known
    enrolled_on: date | None = None
    valid_until: date | None = None
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
