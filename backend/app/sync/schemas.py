"""What the sync routes take and answer (the API contract)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from ..core.ids import ID_LENGTH
from .envelope import Envelope


class EventsIn(BaseModel):
    """A batch from one phone, in its order. At most 50 events or 256 KB (else 413)."""
    device_id: str = Field(min_length=ID_LENGTH, max_length=ID_LENGTH)
    events: list[Envelope]


class EventAnswerOut(BaseModel):
    id: str
    status: str                             # accepted | duplicate | refused
    code: str | None = None                 # refused: why
    speak: str | None = None                # refused: the reason, to say aloud
    show: str | None = None                 # refused: the reason, to show
    result: dict[str, Any] | None = None    # accepted: the ids the service kept, and lines to say
    first_status: str | None = None         # duplicate: what the first answer was


class EventsOut(BaseModel):
    results: list[EventAnswerOut]


class ChangeOut(BaseModel):
    seq: int
    group_id: str
    entity: str             # group | member | bylaws | meeting | attendance | turn | transaction |
                            # group_transaction | bank_transaction | loan_request | loan | proposal |
                            # journal_entry | device_event (refused: needs attention)
    entity_id: str
    op: str                 # insert | update
    member_id: str | None
    at: datetime


class ChangesOut(BaseModel):
    cursor: int             # send it back next time
    more: bool              # another page is waiting: ask again at once
    changes: list[ChangeOut]


class SnapshotGroupOut(BaseModel):
    id: str
    name: str
    kind: str


class SnapshotMemberOut(BaseModel):
    id: str
    name_roman: str
    name_devanagari: str
    status: str


class SnapshotBylawsOut(BaseModel):
    version: int
    effective_from: date
    rules: dict[str, Any]


class SnapshotMeetingOut(BaseModel):
    id: str
    number: int
    date: date
    status: str
    device_id: str | None


class SnapshotDuesOut(BaseModel):
    member_id: str
    savings: int
    voluntary: int
    interest: int
    instalment: int
    fines: int
    arrears: int
    paid: dict[str, int]
    total: int


class SnapshotPositionOut(BaseModel):
    """Her savings and loan at the last sync: the group phone applies the kisht rules offline with
    it, and says it only to her, in her own turn."""
    member_id: str
    savings_total: int
    loan: int


class SnapshotProposalOut(BaseModel):
    id: str
    kind: str
    status: str
    meeting_id: str | None
    for_member_id: str | None


class SnapshotOut(BaseModel):
    group: SnapshotGroupOut
    members: list[SnapshotMemberOut]
    bylaws: SnapshotBylawsOut
    meeting: SnapshotMeetingOut | None      # the meeting being opened or held, if any
    dues_date: date                         # the meeting the dues are for (the open one, or the next planned)
    dues: list[SnapshotDuesOut]
    positions: list[SnapshotPositionOut]    # each active member's savings and loan now
    proposals: list[SnapshotProposalOut]
    phrases_version: str
    cursor: int                             # read /sync/changes from here
