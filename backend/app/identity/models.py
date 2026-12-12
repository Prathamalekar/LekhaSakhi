"""identity's tables: people, roles, passkeys, challenges, devices and their sign-in sessions,
consent, voice-line PINs, voiceprints, Aadhaar check results and lost-phone recoveries.

A person is someone who can sign in or sign: an office bearer, a bookkeeper, a CRP. A member
(didi) becomes a person when she needs a passkey; the role row links the two in one group.
Row-level security (migration 0002): a person, her passkeys and her challenges are visible to
a scope only through a role in one of the scope's groups.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, UniqueConstraint, text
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
    purpose: str                    # register | sign | device (a device's sign-in proof)
    payload_hash: str | None = None  # sha256 hex of the exact thing being signed
    challenge: str                  # base64url
    created_at: datetime = _stamp()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    used_at: datetime | None = _optional_stamp()


class Device(SQLModel, table=True):
    """A phone bound to a person. Its private key stays in the phone's keystore; we keep the
    public key. A group phone is shared and never holds anyone's approval passkey."""
    __tablename__ = "device"  # type: ignore[assignment]
    __table_args__ = (Index("device_one_group_phone", "group_id", unique=True,
                            postgresql_where=text("kind = 'group_phone' AND revoked_at IS NULL")),)

    id: str = _id()
    person_id: str = _ref("person")
    kind: str                       # personal | group_phone
    group_id: str | None = _ref("group", optional=True)   # a group phone's group
    public_key: str                 # base64url SubjectPublicKeyInfo (DER), ECDSA P-256
    app_version: str
    label: str = ""
    integrity: str = "not_checked"  # not_checked | passed (Play Integrity, when configured)
    bound_by: str
    bound_at: datetime = _stamp()
    revoked_at: datetime | None = _optional_stamp()
    revoked_by: str | None = None


class DeviceSession(SQLModel, table=True):
    """One sign-in on one device. Only hashes of the tokens are stored. A refresh replaces the
    row with a new one in the same family; reusing a replaced refresh token ends the family."""
    __tablename__ = "device_session"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("access_hash", name="device_session_access_unique"),
                      UniqueConstraint("refresh_hash", name="device_session_refresh_unique"))

    id: str = _id()
    person_id: str = _ref("person")
    device_id: str = _ref("device")
    family_id: str = Field(index=True, max_length=ID_LENGTH)
    access_hash: str
    access_expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    refresh_hash: str
    refresh_expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    created_at: datetime = _stamp()
    replaced_at: datetime | None = _optional_stamp()
    revoked_at: datetime | None = _optional_stamp()


class Consent(SQLModel, table=True):
    """Her spoken consent, or its withdrawal, for one purpose. Append-only: the latest row for a
    purpose is her answer now. Keeps the notice version she heard and what she said."""
    __tablename__ = "consent"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    # Removing a member added by mistake takes her consent rows with her (registry.members).
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH, ondelete="CASCADE")
    purpose: str
    action: str                     # given | withdrawn
    notice_version: str
    language: str
    said: str                       # her words, as heard ("haan")
    recorded_by: str
    created_at: datetime = _stamp()


class MemberPin(SQLModel, table=True):
    """Her PIN for the voice line, as an Argon2id hash. Five wrong tries lock it."""
    __tablename__ = "member_pin"  # type: ignore[assignment]

    member_id: str = Field(foreign_key="member.id", primary_key=True, max_length=ID_LENGTH)
    group_id: str = _ref("group")
    pin_hash: str
    failed_tries: int = 0
    locked_at: datetime | None = _optional_stamp()
    set_by: str
    set_at: datetime = _stamp()


class Voiceprint(SQLModel, table=True):
    """Her optional voice match: one averaged embedding, encrypted. Advisory only; audio is never kept."""
    __tablename__ = "voiceprint"  # type: ignore[assignment]

    member_id: str = Field(foreign_key="member.id", primary_key=True, max_length=ID_LENGTH)
    group_id: str = _ref("group")
    sealed_embedding: str           # core.crypto.seal_field, context "voiceprint:<member id>"
    model: str
    samples: int
    enrolled_by: str
    enrolled_at: datetime = _stamp()


class IdentityCheck(SQLModel, table=True):
    """The result of an Aadhaar face or fingerprint check through a partner. Never the number."""
    __tablename__ = "identity_check"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = _ref("member")
    kind: str                       # aadhaar
    method: str                     # face | fingerprint
    verified: bool
    reference: str                  # the partner's transaction reference
    partner: str
    checked_by: str
    checked_at: datetime = _stamp()


class Recovery(SQLModel, table=True):
    """Replacing a lost phone: two office bearers and the CRP approve, her old keys are revoked,
    then her new phone is bound."""
    __tablename__ = "recovery"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    person_id: str = _ref("person")
    proposal_id: str = Field(max_length=ID_LENGTH)
    reason: str
    requested_by: str
    created_at: datetime = _stamp()
    approved_at: datetime | None = _optional_stamp()
    finished_at: datetime | None = _optional_stamp()
    new_device_id: str | None = None


class Enrolment(SQLModel, table=True):
    """A single-use code that binds a new phone (S4, identity.enrolment). Only its hash is kept.
    A code for her own phone made by a people manager belongs to that manager's group; one made by
    the server's operator for the very first person belongs to no group (only "*" sees it)."""
    __tablename__ = "enrolment"  # type: ignore[assignment]

    id: str = _id()
    code_hash: str = Field(index=True, max_length=64)
    person_id: str = _ref("person", index=False)
    kind: str                       # personal | group_phone
    group_id: str | None = _ref("group", optional=True, index=False)
    created_by: str
    created_at: datetime = _stamp()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    tries: int = 0                  # wrong codes tried while this one was open
    used_at: datetime | None = _optional_stamp()
    device_id: str | None = _ref("device", optional=True, index=False)
