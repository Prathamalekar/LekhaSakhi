"""The sync module's two tables (migration 0014)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now

ACCEPTED, REFUSED = "accepted", "refused"


class DeviceEvent(SQLModel, table=True):
    """One signed event from a phone, stored once its signature, hash and place in the phone's
    chain checked out. Append-only. A refused one stays in the chain and needs attention."""
    __tablename__ = "device_event"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("device_id", "seq", name="device_event_chain"),)

    id: str = Field(primary_key=True, max_length=ID_LENGTH)          # made on the phone
    device_id: str = Field(foreign_key="device.id", max_length=ID_LENGTH)
    person_id: str = Field(max_length=ID_LENGTH)                    # who was signed in on it
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    meeting_id: str | None = Field(default=None, max_length=ID_LENGTH)
    seq: int
    prev_hash: str
    type: str
    at: datetime = Field(sa_type=DateTime(timezone=True))           # the phone's clock
    hash: str
    envelope: str = Field(sa_type=Text)                             # canonical JSON, signature included
    received_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    status: str                                                     # accepted | refused
    code: str | None = None                                         # why it was refused
    result: str = Field(sa_type=Text)                               # JSON: the answer it got


class Change(SQLModel, table=True):
    """One row inserted or updated, for phones to catch up. seq is given at commit (sync.feed)."""
    __tablename__ = "change"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("seq", name="change_seq_unique"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    seq: int | None = Field(default=None, sa_column=Column(BigInteger, nullable=True))
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    entity: str
    entity_id: str
    op: str                                                         # insert | update | delete
    member_id: str | None = Field(default=None, max_length=ID_LENGTH)   # the member it is about, if any
    at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
