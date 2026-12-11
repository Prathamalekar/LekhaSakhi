"""livelihoods' tables: her activities and her diary entries.

An entry is drafted from her words, read back and kept only after her "haan" (draft, then kept).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.money import WholeRupees
from ..core.time import now

ACTIVITY_KINDS = ("farming", "dairy", "goats", "poultry", "fishery", "tailoring", "shop", "labour", "crafts",
                  "food", "services", "other")
DRAFT, KEPT, DROPPED = "draft", "kept", "dropped"
IN, OUT = "in", "out"


class Activity(SQLModel, table=True):
    __tablename__ = "livelihood_activity"  # type: ignore[assignment]

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    kind: str                               # one of ACTIVITY_KINDS
    name: str = ""                          # her words ("bakri palan")
    started_on: date | None = None
    status: str = "active"                  # active | stopped
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))


class IncomeEntry(SQLModel, table=True):
    __tablename__ = "livelihood_entry"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("amount > 0", name="livelihood_entry_amount_positive"),
                      CheckConstraint("direction IN ('in', 'out')", name="livelihood_entry_direction"))

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    activity_id: str | None = Field(default=None, foreign_key="livelihood_activity.id", max_length=ID_LENGTH)
    direction: str                          # in (income) | out (a cost)
    amount: int = Field(sa_type=WholeRupees())
    day: date
    note: str = ""
    utterance: str = ""
    status: str = DRAFT                     # draft | kept | dropped
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
