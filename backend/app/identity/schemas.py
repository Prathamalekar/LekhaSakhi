"""identity's request and response shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from ..schemas import PhraseOut as PhraseLine   # one spoken-and-shown line


class OfficeBearerOut(BaseModel):
    role: str
    person_id: str
    name: str
    member_id: str | None
    has_passkey: bool


class OfficeBearersOut(BaseModel):
    locked: bool                 # once anyone has a passkey, only the office bearers can change the posts
    office_bearers: list[OfficeBearerOut]


class OfficeBearersIn(BaseModel):
    president: str
    secretary: str
    treasurer: str
    resolution: str = Field(default="", max_length=500)


class PasskeyIn(BaseModel):
    credential: dict[str, Any]   # the browser's PublicKeyCredential, as JSON
    device_label: str = Field(default="", max_length=80)


class PersonIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)


class RoleIn(BaseModel):
    role: str                    # bookkeeper | crp | member (office bearers change through /office-bearers)
    member_id: str | None = None
    resolution: str = Field(default="", max_length=500)


class RoleOut(BaseModel):
    id: str
    person_id: str
    name: str
    role: str
    member_id: str | None
    started_at: datetime
    ended_at: datetime | None


class DeviceIn(BaseModel):
    person_id: str
    public_key: str = Field(min_length=40, max_length=400)    # base64url SPKI DER, ECDSA P-256
    app_version: str = Field(min_length=1, max_length=40)
    kind: str = "personal"                                    # personal | group_phone
    label: str = Field(default="", max_length=80)
    integrity_token: str | None = Field(default=None, max_length=8000)


class EnrolmentIn(BaseModel):
    person_id: str
    kind: str = "personal"                                    # personal | group_phone


class EnrolmentOut(BaseModel):
    id: str
    code: str                   # 8 digits, shown this once; read it to her
    person_id: str
    kind: str
    expires_at: datetime


class RedeemIn(BaseModel):
    code: str = Field(pattern=r"^[0-9]{8}$")
    public_key: str = Field(min_length=40, max_length=400)    # base64url SPKI DER, ECDSA P-256
    app_version: str = Field(min_length=1, max_length=40)
    kind: str = "personal"                                    # must be the code's kind
    integrity_token: str | None = Field(default=None, max_length=8000)


class DeviceOut(BaseModel):
    id: str
    person_id: str
    kind: str
    group_id: str | None
    label: str
    app_version: str
    integrity: str
    bound_at: datetime
    revoked_at: datetime | None


class MeDeviceOut(BaseModel):
    id: str
    kind: str                   # personal | group_phone


class MeFederationOut(BaseModel):
    group_id: str
    name: str
    kind: str                   # vo | clf
    roles: list[str]


class MeOut(BaseModel):
    """Who this phone is signed in as: the app picks its mode (meeting, her space, console) from it."""
    person_id: str
    name: str
    group_id: str | None        # the SHG this app runs (none until one is created)
    member_id: str | None       # the member she is in that group, if she is one
    roles: list[str]            # her roles there today
    admin: bool                 # the local development user only
    device: MeDeviceOut | None  # the phone the token belongs to (none for the development user)
    federations: list[MeFederationOut] = []   # the VOs and CLFs where she holds a role


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class DeviceChallengeIn(BaseModel):
    device_id: str


class DeviceChallengeOut(BaseModel):
    challenge: str               # sign b"lekhasakhi:device:" + these raw bytes with the phone's key
    expires_in: int


class SessionIn(BaseModel):
    device_id: str
    challenge: str
    signature: str               # base64url ECDSA P-256 / SHA-256, DER or raw r||s


class RefreshIn(BaseModel):
    refresh_token: str
    challenge: str
    signature: str


class TokensOut(BaseModel):
    access_token: str
    access_expires_at: datetime
    refresh_token: str
    refresh_expires_at: datetime
    person_id: str
    device_id: str
    token_type: str = "Bearer"


class NoticeOut(BaseModel):
    version: str
    purposes: list[str]
    lines: list[PhraseLine]


class ConsentIn(BaseModel):
    purposes: list[str] = Field(min_length=1, max_length=10)
    said: str = Field(min_length=1, max_length=200)          # her words, as heard
    notice_version: str
    language: str = "hi"


class WithdrawIn(BaseModel):
    said: str = Field(default="", max_length=200)


class ConsentOut(BaseModel):
    purpose: str
    action: str
    notice_version: str
    language: str
    said: str
    created_at: datetime


class ConsentsOut(BaseModel):
    member_id: str
    notice_version: str
    given: list[str]
    answers: list[ConsentOut]


class PinIn(BaseModel):
    pin: str = Field(min_length=1, max_length=12)


class PinCheckOut(BaseModel):
    ok: bool
    tries_left: int
    line: PhraseLine


class VoiceEnrolIn(BaseModel):
    clips: list[str] = Field(min_length=1, max_length=6)     # base64 audio; never stored


class VoiceClipIn(BaseModel):
    clip: str = Field(min_length=1, max_length=2_800_000)


class VoiceprintOut(BaseModel):
    member_id: str
    model: str
    samples: int
    enrolled_at: datetime
    line: PhraseLine


class VoiceCheckOut(BaseModel):
    score: float
    live: bool
    matches: bool
    advisory: bool               # always true: a voice match never approves anything
    line: PhraseLine


class AadhaarIn(BaseModel):
    token: str = Field(min_length=1, max_length=4000)        # the partner SDK's one-time token, never the number
    method: str                                               # face | fingerprint


class AadhaarOut(BaseModel):
    verified: bool
    method: str
    reference: str
    partner: str
    checked_at: datetime
    line: PhraseLine


class RecoveryIn(BaseModel):
    person_id: str
    reason: str = Field(min_length=1, max_length=300)


class RecoveryFinishIn(BaseModel):
    public_key: str = Field(min_length=40, max_length=400)
    app_version: str = Field(min_length=1, max_length=40)
    label: str = Field(default="", max_length=80)
    integrity_token: str | None = Field(default=None, max_length=8000)


class RecoveryOut(BaseModel):
    id: str
    person_id: str
    proposal_id: str
    reason: str
    created_at: datetime
    approved_at: datetime | None
    finished_at: datetime | None
    new_device_id: str | None
