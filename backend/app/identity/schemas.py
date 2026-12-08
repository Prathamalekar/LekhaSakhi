"""identity's request and response shapes."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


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
