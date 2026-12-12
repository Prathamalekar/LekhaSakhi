"""trust's tables: flags for odd patterns, disputes, data-rights requests, fingerprint
publications and incidents.

- trust_flag: one odd pattern (`scan_anomalies`) or sync problem (`scan_sync_health`), or broken
  books found by the nightly check. One row per group, rule and subject, ever: scanning again
  never raises it twice, and a flag someone cleared stays cleared. Ids and numbers only, never a
  name: the line is built when it is read.
- dispute: a member disagrees with her record (`open_dispute`); settled in a meeting
  (`resolve_dispute`), by a correction the office bearers approve or by an explanation.
- data_request: her rights over her data (`data_request`): access, correction, nominee, erasure.
  The detail names the fields changed, never their values.
- fingerprint_publication: each attempt to send a day's root to the public log. Append-only.
- incident: a breach being handled (`incident`), with its deadlines and steps. No group: only the
  server's operator, through `python -m app.trust.incident`, reads and writes it.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now


def _id():
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, optional: bool = False, index: bool = True):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index, max_length=ID_LENGTH)


def _plain_id():
    return Field(default=None, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


OPEN, CLEARED = "open", "cleared"


class TrustFlag(SQLModel, table=True):
    """An odd pattern for a person to look at. It accuses nobody: the reason says what was seen."""
    __tablename__ = "trust_flag"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "rule", "subject", name="trust_flag_once"),)

    id: str = _id()
    group_id: str = _ref("group")
    rule: str                       # cash_gap | many_corrections | same_amounts | absent_paid
                                    # | office_bearer_loan | phone_refused | phone_silent | books_broken
    subject: str                    # what it is about: a meeting, loan, device or entry id (unique per rule)
    meeting_id: str | None = _plain_id()
    member_id: str | None = _plain_id()
    detail: str = "{}"              # JSON: numbers and ids, never a name
    status: str = OPEN              # open | cleared
    first_seen_at: datetime = _stamp()
    last_seen_at: datetime = _stamp()
    cleared_by: str | None = None
    cleared_at: datetime | None = _optional_stamp()
    note: str = ""                  # what the person who cleared it found


class Dispute(SQLModel, table=True):
    """    open ──"correct"──▶ correcting ──proposal carried out──▶ corrected
             │                  └──proposal refused or expired──▶ open
             └──"explain"──▶ explained ──she sends it to her VO──▶ open (the VO's advice to come)
    """
    __tablename__ = "dispute"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = _ref("member")
    entry_id: str | None = _plain_id()  # the journal entry she disagrees with, when she knows it
    said: str                       # her words
    status: str = OPEN              # open | correcting | corrected | explained
    opened_by: str
    opened_at: datetime = _stamp()
    meeting_id: str | None = _plain_id()   # the meeting it was settled in
    decision: str = ""              # correct | explain
    decision_said: str = ""         # the group's words, read aloud
    proposal_id: str | None = _plain_id()  # the correction, when the group found her right
    resolved_by: str | None = None
    resolved_at: datetime | None = _optional_stamp()
    escalated_to: str | None = Field(default=None, index=True, max_length=ID_LENGTH)   # the VO she sent it to
    escalated_at: datetime | None = _optional_stamp()
    escalation_said: str = ""       # why, in her words
    vo_advice: str = ""             # the VO's advice, in its words; the group still decides in its meeting
    advised_by: str | None = None
    advised_at: datetime | None = _optional_stamp()


class DataRequest(SQLModel, table=True):
    """One request about her data, and what came of it."""
    __tablename__ = "data_request"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = _ref("member")
    kind: str                       # access | correction | nominee | erasure
    said: str                       # her words
    status: str                     # done | waiting (erasure, for the signatures) | refused
    detail: str = "{}"              # JSON: fields changed, or why refused; never values
    proposal_id: str | None = _plain_id()
    created_by: str
    created_at: datetime = _stamp()
    done_at: datetime | None = _optional_stamp()


class FingerprintPublication(SQLModel, table=True):
    """One try at sending a day's root outside. Hashes only. Append-only."""
    __tablename__ = "fingerprint_publication"  # type: ignore[assignment]

    id: str = _id()
    day: date = Field(index=True)
    root: str
    destination: str                # public_log
    status: str                     # sent | not_set | failed
    receipt: str = ""               # what the log answered (its entry id), or the error's type
    attempted_at: datetime = _stamp()


class Incident(SQLModel, table=True):
    """A security incident: when it was noticed, the deadlines that run from then, and the steps."""
    __tablename__ = "incident"  # type: ignore[assignment]

    id: str = _id()
    kind: str                       # breach | unauthorised_access | loss | outage | other
    summary: str                    # what happened, without any member's data
    detected_at: datetime = Field(sa_type=DateTime(timezone=True))
    personal_data: bool             # personal data was or may have been affected
    groups: str = "[]"              # JSON: ids of the groups affected
    members_affected: int = 0
    steps: str = "[]"               # JSON: [{"key", "done_at", "by", "note"}]
    status: str = OPEN              # open | closed
    opened_by: str
    created_at: datetime = _stamp()
    closed_at: datetime | None = _optional_stamp()
