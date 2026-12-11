"""notify's table: one row per message to one member's phone.

The row holds what the message is about (kind and ref), never its text: the text is built from the
books when it is sent. One row per kind, member and ref, so a receipt is never sent twice.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now

RECEIPT, REMINDER, BALANCE_CALL = "receipt", "reminder", "balance_call"
QUEUED, SENT, FAILED, NOT_SET, LATE, NO_PHONE = "queued", "sent", "failed", "not_set", "late", "no_phone"
MAX_ATTEMPTS = 3


class Message(SQLModel, table=True):
    """    queued ──sent──▶ sent
             ├──three failures──▶ failed
             ├──Twilio not set──▶ not_set
             ├──no phone number──▶ no_phone
             └──a reminder after its meeting──▶ late
    """
    __tablename__ = "notify_message"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("kind", "member_id", "ref", name="notify_message_once"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    kind: str                       # receipt | reminder | balance_call
    channel: str                    # whatsapp | call
    ref: str                        # receipt: the journal entry; reminder: the meeting's date; call: its own id
    status: str = QUEUED
    attempts: int = 0
    provider_id: str = ""           # Twilio's message or call SID
    error: str = ""                 # the failure's kind (timeout, rejected...), never the provider's words
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    sent_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
