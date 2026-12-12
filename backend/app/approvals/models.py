"""approvals' tables: a proposal for every money or rule change, and the signatures on it.

A proposal's content never changes after it is made (a trigger refuses it); only its status
moves on. Signatures are append-only and keep the full WebAuthn assertion, so anyone can check
later that each office bearer's key signed exactly this proposal's hash.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now

DRAFT, WAITING, APPROVED, EXECUTED = "draft", "waiting", "approved", "executed"
REJECTED, EXPIRED, CANCELLED, FAILED = "rejected", "expired", "cancelled", "failed"
OPEN_STATUSES = (DRAFT, WAITING, APPROVED)
APPROVE, REJECT = "approve", "reject"


def _ref(table: str, *, optional: bool = False, index: bool = True):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index, max_length=ID_LENGTH)


class Proposal(SQLModel, table=True):
    __tablename__ = "proposal"  # type: ignore[assignment]

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = _ref("group")
    meeting_id: str | None = _ref("meeting", optional=True)
    kind: str                         # loan | withdrawal | deposit | correction | meeting_open | meeting_seal | ...
    payload: str                      # canonical JSON of what is being decided
    payload_hash: str                 # sha256 of the signed document (approvals.proposals.document)
    for_member_id: str | None = _ref("member", optional=True, index=False)   # she may not sign her own
    requested_by: str                 # the person who asked (or the development user)
    required_count: int
    required_roles: str               # JSON list
    rules_version: str
    bylaws_version: int | None = None   # the group's bylaws version the requirement was read from
    needs_consent: bool = False       # the member it is for must say "haan" herself before anyone signs
    consent: str = ""                 # how she said it: "said:haan", or "loan_request:<id>" she confirmed
    consent_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    status: str = DRAFT
    reason: str = ""                  # why it was rejected or failed, as said
    result: str = "{}"                # JSON: what the executor did
    created_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    decided_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
    executed_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class Signature(SQLModel, table=True):
    __tablename__ = "signature"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("proposal_id", "person_id", name="signature_one_per_person"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    proposal_id: str = _ref("proposal")
    person_id: str = _ref("person", index=False)
    role: str                         # her office-bearer post when she signed
    decision: str                     # approve | reject
    reason: str = ""
    passkey_id: str = _ref("passkey", index=False)
    challenge: str                    # base64url; ends with the proposal's hash
    authenticator_data: str           # base64url
    client_data_json: str             # base64url
    signature: str                    # base64url
    signed_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
    # Made offline (sync, S3): the challenge was made on the phones from the request event's hash,
    # the group phone's nonce and the time it was asked, so those are kept to check it again.
    subject_event_id: str | None = Field(default=None, max_length=ID_LENGTH)
    subject_hash: str | None = None
    nonce: str | None = None
    issued_at: str | None = None              # as signed (ISO 8601 text)


class OfflineNonce(SQLModel, table=True):
    """A nonce an offline signature used: each is good once in its group."""
    __tablename__ = "offline_nonce"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "nonce", name="offline_nonce_once"),)

    id: str = Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)
    group_id: str = _ref("group", index=False)
    nonce: str = Field(max_length=40)
    person_id: str = Field(max_length=ID_LENGTH)
    proposal_id: str = Field(max_length=ID_LENGTH)
    used_at: datetime = Field(default_factory=now, sa_type=DateTime(timezone=True))
