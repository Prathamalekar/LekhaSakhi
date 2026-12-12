"""notify's tables: one row per message to one member's phone, and her choices for them.

A message row holds what the message is about (kind and ref), never its text: the text is built from
the books when it is sent. One row per kind, member and ref, so a receipt is never sent twice and a
need is reminded once. A voice note's audio is made when Twilio fetches it, with a token whose hash
is kept here (`media_hash`), never the token.

Her choices (`notify_preference`) are versions: a draft read back to her, kept after her "haan"; the
newest kept one counts.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now

RECEIPT, REMINDER, DUE, BALANCE_CALL = "receipt", "reminder", "due", "balance_call"
WHATSAPP, VOICE_NOTE, CALL, NO_MESSAGES = "whatsapp", "voice_note", "call", "none"
CHANNELS = (WHATSAPP, VOICE_NOTE, NO_MESSAGES)     # what she may choose; a call is only on her asking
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
    kind: str                       # receipt | reminder | due | balance_call
    channel: str                    # whatsapp | voice_note | call
    ref: str                        # receipt: the journal entry; reminder: the meeting's date; due: the
                                    # instalment's date; call: its own id
    status: str = QUEUED
    attempts: int = 0
    provider_id: str = ""           # Twilio's message or call SID
    error: str = ""                 # the failure's kind (timeout, rejected...), never the provider's words
    media_hash: str = ""            # a voice note: SHA-256 of the token in its audio's address
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    sent_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class Preference(SQLModel, table=True):
    """How she wants her messages: channel, language and the hour reminders come (never in quiet hours)."""
    __tablename__ = "notify_preference"  # type: ignore[assignment]
    __table_args__ = (CheckConstraint("remind_hour BETWEEN 0 AND 23", name="notify_preference_hour"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = Field(foreign_key="group.id", index=True, max_length=ID_LENGTH)
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH)
    channel: str                    # whatsapp | voice_note | none
    language: str                   # a language the app speaks (hi, mr)
    remind_hour: int                # India time, outside quiet hours
    said: str = ""                  # her words, when she said it (at most 200 characters)
    status: str = "draft"           # draft | kept | dropped
    created_by: str
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    confirmed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
