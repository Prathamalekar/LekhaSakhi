"""identity's tables: people, their roles in groups, their passkeys and single-use challenges.

A person is someone who can sign in or sign: an office bearer, a bookkeeper, a CRP. A member
(didi) becomes a person when she needs a passkey; the role row links the two in one group.
Row-level security (migration 0002): a person, her passkeys and her challenges are visible to
a scope only through a role in one of the scope's groups.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

from ..core.ids import ID_LENGTH, new_id
from ..core.time import now


def _id():
    return Field(default_factory=new_id, primary_key=True, max_length=ID_LENGTH)


def _ref(table: str, *, optional: bool = False, index: bool = True):
    return Field(default=None if optional else ..., foreign_key=f"{table}.id", index=index, max_length=ID_LENGTH)


def _stamp():
    return Field(default_factory=now, sa_type=DateTime(timezone=True))


def _optional_stamp():
    return Field(default=None, sa_type=DateTime(timezone=True))


class PersonRecord(SQLModel, table=True):
    """A person who can sign. Not the request's caller (that is identity.current.Person)."""
    __tablename__ = "person"  # type: ignore[assignment]

    id: str = _id()
    name: str
    phone: str | None = None
    created_at: datetime = _stamp()


class Role(SQLModel, table=True):
    """One role of one person in one group, from a date until it ends. Never deleted, only ended."""
    __tablename__ = "role"  # type: ignore[assignment]

    id: str = _id()
    person_id: str = _ref("person")
    group_id: str = _ref("group")
    role: str                       # president | secretary | treasurer | bookkeeper | crp | member
    member_id: str | None = _ref("member", optional=True, index=False)   # the member she is, if any
    resolution: str = ""            # the group's spoken resolution, as text
    granted_by: str                 # the person (or the development user) who recorded it
    started_at: datetime = _stamp()
    ended_at: datetime | None = _optional_stamp()


class Passkey(SQLModel, table=True):
    """A WebAuthn public key. The private key never leaves her phone."""
    __tablename__ = "passkey"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("credential_id", name="passkey_credential_id_unique"),)

    id: str = _id()
    person_id: str = _ref("person")
    credential_id: str              # base64url, as the browser reports it
    public_key: str                 # base64url COSE key
    sign_count: int = 0
    transports: str = "[]"          # JSON list
    device_label: str = ""
    created_at: datetime = _stamp()
    revoked_at: datetime | None = _optional_stamp()


class Challenge(SQLModel, table=True):
    """A single-use WebAuthn challenge. For a signature it carries the hash of what she heard."""
    __tablename__ = "challenge"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("challenge", name="challenge_unique"),)

    id: str = _id()
    person_id: str = _ref("person")
    purpose: str                    # register | sign
    payload_hash: str | None = None  # sha256 hex of the exact thing being signed
    challenge: str                  # base64url
    created_at: datetime = _stamp()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    used_at: datetime | None = _optional_stamp()
