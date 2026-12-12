"""registry's request and response shapes."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from ..schemas import PhraseOut

Short = Field(default=None, max_length=80)


class GroupFieldsIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    shg_type: str | None = None
    special_tags: list[str] | None = Field(default=None, max_length=10)
    formation_date: date | None = None
    promoted_by: str | None = None
    status: str | None = None
    system_tag: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=300)
    lgd_code: str | None = Field(default=None, max_length=12)


class GroupCreateIn(GroupFieldsIn):
    kind: str = "shg"
    name: str = Field(min_length=1, max_length=80)


class GroupUpdateIn(GroupFieldsIn):
    reason: str = Field(default="", max_length=300)


class PlaceOut(BaseModel):
    lgd_code: str
    level: str
    name: str
    name_local: str
    parent_code: str | None


class ProfileOut(BaseModel):
    id: str
    version: int
    profile: dict[str, Any]
    missing: list[str]               # LokOS's required fields still empty
    place: list[PlaceOut]            # state first, down to the group's own place


class VersionOut(BaseModel):
    version: int
    profile: dict[str, Any]
    reason: str
    changed_by: str
    created_at: datetime


class LokosCodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    on: date


class NoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=300)


class ParentIn(BaseModel):
    parent_id: str


class BylawsIn(BaseModel):
    rules: dict[str, Any]
    effective_from: date
    resolution: str = Field(min_length=1, max_length=500)


class BylawsOut(BaseModel):
    version: int
    effective_from: date
    rules: dict[str, Any]
    resolution: str


class BankAccountIn(BaseModel):
    member_id: str | None = None
    bank_name: str = Field(min_length=1, max_length=80)
    branch: str = Field(min_length=1, max_length=80)
    ifsc: str = Field(min_length=11, max_length=11)
    number: str = Field(min_length=9, max_length=24)
    opened_on: date | None = None
    passbook_checked: bool = False


class BankAccountOut(BaseModel):
    id: str
    member_id: str | None
    bank_name: str
    branch: str
    ifsc: str
    masked_number: str               # never the full number
    opened_on: date | None
    is_primary: bool
    passbook_checked: bool
    upi_address: str | None = None


class MemberProfileIn(BaseModel):
    base_version: int | None = None  # the version this edit started from: a clash with a later edit is held
    name_roman: str | None = Field(default=None, max_length=60)
    name_devanagari: str | None = Field(default=None, max_length=60)
    relation_name: str | None = Short
    relation_type: str | None = None
    gender: str | None = None
    date_of_birth: date | None = None
    age_years: int | None = None
    language: str | None = None
    phones: list[str] | None = Field(default=None, max_length=4)
    kyc_document_type: str | None = Short
    kyc_id_type: str | None = Short
    kyc_id_number: str | None = Field(default=None, max_length=24)
    insurance_type: str | None = Short
    insurance_valid_until: date | None = None
    cadre_category: str | None = Short
    cadre_role: str | None = Short
    nominee_name: str | None = Short
    nominee_relation: str | None = Short
    photo_key: str | None = Field(default=None, max_length=200)
    joined_on: date | None = None


class MemberProfileOut(BaseModel):
    id: str
    version: int = 1                 # each change adds one (registry.profile_versions)
    conflict_id: str | None = None   # this edit clashed with a later one on some fields: held for a person
    name_roman: str
    name_devanagari: str
    relation_name: str
    relation_type: str
    gender: str
    date_of_birth: date | None
    age_years: int | None
    language: str
    phones: list[str]
    kyc_document_type: str
    kyc_id_type: str
    kyc_id_masked: str               # "XXXX" + last four, never the number
    aadhaar_verified: bool | None    # the only Aadhaar fact kept (identity.aadhaar)
    insurance_type: str
    insurance_valid_until: date | None
    cadre_category: str
    cadre_role: str
    nominee_name: str
    nominee_relation: str
    photo_key: str | None
    joined_on: date | None
    left_on: date | None
    status: str
    status_reason: str
    settlement_pending: bool
    lokos_code: str | None
    name_variants: list[str]


class MemberStatusIn(BaseModel):
    status: str
    reason: str = Field(default="", max_length=300)
    on: date | None = None


class VariantIn(BaseModel):
    text: str = Field(min_length=1, max_length=60)


class DirectoryEntryOut(BaseModel):
    member_id: str
    name_roman: str
    name_devanagari: str
    variants: list[str]
    photo_key: str | None
    roles: list[str]
    status: str
    lokos_code: str | None


class DirectoryOut(BaseModel):
    version: str
    members: list[DirectoryEntryOut]


class CutoffIn(BaseModel):
    cutoff_date: date
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=100)
    earnings: int = 0


class CutoffRowOut(BaseModel):
    row: int
    member_id: str
    name: str
    savings: dict[str, int]
    loans: list[dict[str, Any]]
    confirmed: bool
    line: PhraseOut


class CutoffOut(BaseModel):
    id: str
    status: str
    cutoff_date: date
    sheet_hash: str
    totals: dict[str, Any]
    totals_line: PhraseOut
    rows: list[CutoffRowOut]
    proposal_id: str | None
    meeting_id: str | None


class SaidIn(BaseModel):
    said: str = Field(min_length=1, max_length=200)


class ProfileConflictOut(BaseModel):
    id: str
    member_id: str
    member_name: str
    base_version: int
    fields: dict[str, dict[str, Any]]    # field -> {"current": ..., "proposed": ...}
    status: str
    created_at: datetime


class ConflictChoiceIn(BaseModel):
    keep: str                            # current | proposed
