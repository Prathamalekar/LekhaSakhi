"""approvals' request and response shapes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from ..schemas import PhraseOut


class SignedOut(BaseModel):
    person_id: str
    name: str
    role: str
    decision: str
    reason: str
    signed_at: datetime


class SignerOut(BaseModel):
    person_id: str
    name: str
    name_devanagari: str | None = None   # for the spoken ask ("अनीता जी, ...")
    role: str
    member_id: str | None
    can_sign: bool
    why_not: str | None         # not_waiting | no_passkey | own_request | signed_already | not_present | ...


class ProposalOut(BaseModel):
    id: str
    kind: str
    status: str
    meeting_id: str | None
    for_member_id: str | None
    payload: dict[str, Any]
    payload_hash: str
    required_count: int
    approvals: int
    signed: list[SignedOut]
    signers: list[SignerOut]
    read_back: PhraseOut        # what is being decided, said before anyone signs
    status_line: PhraseOut      # where it stands now
    reason: str
    result: dict[str, Any]
    expires_at: datetime
    rules_version: str = ""
    bylaws_version: int | None = None
    needs_consent: bool = False     # the member it is for must say "haan" herself first
    consented: bool = False


class ConsentIn(BaseModel):
    said: str = Field(max_length=200)


class StatusOut(BaseModel):
    id: str
    kind: str
    status: str
    approvals: int
    left: int
    needs_consent: bool
    consented: bool
    line: PhraseOut
    expires_at: datetime


class InvolvedOut(BaseModel):
    proposal: ProposalOut
    as_: str = Field(serialization_alias="as")    # requester | member | signer


class SignatureOptionsIn(BaseModel):
    person_id: str


class SignatureIn(BaseModel):
    credential: dict[str, Any]
    decision: Literal["approve", "reject"] = "approve"
    reason: str = Field(default="", max_length=500)


class PauseIn(BaseModel):
    reason: str = Field(default="", max_length=500)
