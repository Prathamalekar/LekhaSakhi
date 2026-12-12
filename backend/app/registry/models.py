"""registry's tables: community organisations (SHG, VO, CLF) and their profile versions,
members and their spoken name variants, bylaws versions, bank accounts, LGD places and
cut-off sheets.

Field names follow LokOS's public manuals (docs/PRODUCT_SPEC.md, "LokOS-ready data model").
A profile is never overwritten: every change is a new `group_version` row. Bylaws are versioned
with an effective-from date and never edited. Bank account numbers are stored only encrypted
(core.crypto) with the last four digits for display. No Aadhaar number is ever stored.
"""

from __future__ import annotations

from datetime import date, datetime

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


class Group(SQLModel, table=True):
    """A community organisation's profile: an SHG, a VO or a CLF (LokOS's CBO profile).
    The row is the current version; every version is kept in `group_version`."""
    __tablename__ = "group"  # type: ignore[assignment]
    __table_args__ = (Index("group_lokos_code_unique", "lokos_code", unique=True,
                            postgresql_where=text("lokos_code IS NOT NULL")),)

    id: str = _id()
    name: str
    kind: str = "shg"                         # shg | vo | clf
    lokos_code: str | None = None             # LokOS "Group Code", once the block approves it
    lokos_code_on: date | None = None
    shg_type: str | None = None               # new | revived | pre_nrlm (SHGs)
    special_tags: str = "[]"                  # JSON list, e.g. ["pvtg", "elderly", "disability"]
    formation_date: date | None = None
    promoted_by: str | None = None            # srlm | ngo | bank | government | other
    status: str = "active"                    # active | inactive | closed
    approval_state: str = "draft"             # draft | uploaded | approved | rejected (LokOS)
    approval_note: str = ""                   # the block's reason, if rejected
    system_tag: str | None = None             # LokOS "System Tag (other Id)"
    address: str = ""
    lgd_code: str | None = None               # SHG: village; VO: gram panchayat or village; CLF: block
    parent_id: str | None = Field(default=None, foreign_key="group.id", max_length=ID_LENGTH)  # VO, or CLF
    version: int = 1
    # Savings, meeting day and rates live in the bylaws (registry.bylaws.bylaws_on), never here.


class GroupVersion(SQLModel, table=True):
    """One version of a profile, as it was saved. Append-only."""
    __tablename__ = "group_version"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "version", name="group_version_unique"),)

    id: str = _id()
    group_id: str = _ref("group")
    version: int
    profile: str                              # canonical JSON of the profile fields
    reason: str = ""
    changed_by: str
    created_at: datetime = _stamp()


class Member(SQLModel, table=True):
    """A member's profile (LokOS's member profile). Her money is in the ledger, never here."""
    __tablename__ = "member"  # type: ignore[assignment]
    __table_args__ = (Index("member_lokos_code_unique", "lokos_code", unique=True,
                            postgresql_where=text("lokos_code IS NOT NULL")),)

    id: str = _id()
    group_id: str = _ref("group")
    name_roman: str
    name_devanagari: str
    relation_name: str = ""                   # husband's or father's name
    relation_type: str = ""                   # husband | father | mother | other
    gender: str = "female"                    # female | male | other
    date_of_birth: date | None = None
    age_years: int | None = None              # when the date of birth is not known
    language: str = "hi"
    phones: str = "[]"                        # JSON list
    kyc_document_type: str = ""               # LokOS "Document Type"
    kyc_id_type: str = ""                     # LokOS "ID type" (never Aadhaar)
    kyc_id_sealed: str | None = None          # the "Other ID" number, encrypted (core.crypto)
    kyc_id_last4: str = ""
    insurance_type: str = ""                  # LokOS "Insurance"
    insurance_valid_until: date | None = None  # LokOS "Validity/Maturity Date"
    cadre_category: str = ""                  # LokOS "Cadre category"
    cadre_role: str = ""                      # LokOS "Cadre Role"
    nominee_name: str = ""
    nominee_relation: str = ""
    photo_key: str | None = None              # a key in object storage, once it exists
    joined_on: date | None = None
    left_on: date | None = None
    status: str = "active"                    # active | inactive | left | deceased
    status_reason: str = ""
    settlement_pending: bool = False          # she left or died: ledger.settle_member must run
    lokos_code: str | None = None             # LokOS member code, generated after block approval
    lokos_code_on: date | None = None
    version: int = 1                          # each profile change adds one (registry.profile_versions)
    # Spoken name variants are rows of name_variant; her money is computed from the ledger.


class MemberChange(SQLModel, table=True):
    """One change to her profile: which fields went from what to what, and who changed them. The
    history behind "profile edits keep the latest version" (an encrypted ID is noted, never copied)."""
    __tablename__ = "member_change"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("member_id", "version", name="member_change_once"),)

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = _ref("member")
    version: int                              # the profile's version after this change
    fields: str                               # JSON {field: {"from": ..., "to": ...}}
    changed_by: str
    created_at: datetime = _stamp()


class ProfileConflict(SQLModel, table=True):
    """Two edits to the same field of her profile, the later one made without seeing the earlier
    (`resolve_conflict`): held for a person to choose. Her other fields were saved as usual."""
    __tablename__ = "profile_conflict"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = _ref("member")
    base_version: int                         # the version the later edit started from
    fields: str                               # JSON {field: {"current": ..., "proposed": ...}}
    proposed_by: str
    created_at: datetime = _stamp()
    status: str = "open"                      # open | kept_current | took_proposed
    resolved_by: str | None = None
    resolved_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))


class NameVariant(SQLModel, table=True):
    """Another spelling of her name the recogniser produces. Feeds the voice name matcher."""
    __tablename__ = "name_variant"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("member_id", "text", name="name_variant_unique"),)

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str = Field(foreign_key="member.id", index=True, max_length=ID_LENGTH, ondelete="CASCADE")
    text: str
    added_by: str
    created_at: datetime = _stamp()


class Bylaws(SQLModel, table=True):
    """One version of the group's rules, in force from a date. Append-only: old versions stay
    so that any past calculation can be done again."""
    __tablename__ = "bylaws"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("group_id", "version", name="bylaws_version_unique"),)

    id: str = _id()
    group_id: str = _ref("group")
    version: int
    effective_from: date
    rules: str                                # canonical JSON (registry.bylaws.Rules)
    resolution: str
    set_by: str
    created_at: datetime = _stamp()


class BankAccount(SQLModel, table=True):
    """A bank account of the group, or of one member. The number is kept only encrypted."""
    __tablename__ = "bank_account"  # type: ignore[assignment]
    __table_args__ = (
        Index("bank_account_one_primary_group", "group_id", unique=True,
              postgresql_where=text("member_id IS NULL AND is_primary AND closed_at IS NULL")),
        Index("bank_account_one_primary_member", "member_id", unique=True,
              postgresql_where=text("member_id IS NOT NULL AND is_primary AND closed_at IS NULL")),
    )

    id: str = _id()
    group_id: str = _ref("group")
    member_id: str | None = _ref("member", optional=True)
    bank_name: str
    branch: str
    ifsc: str
    number_sealed: str                        # core.crypto, context "bank_account:<id>"
    number_last4: str
    opened_on: date | None = None
    is_primary: bool = False
    passbook_checked: bool = False
    upi_address: str | None = None             # only where the bank gives the account one (bank.upi)
    added_by: str
    created_at: datetime = _stamp()
    closed_at: datetime | None = _optional_stamp()


class Location(SQLModel, table=True):
    """A place from the Local Government Directory (LGD): reference data, the same for everyone."""
    __tablename__ = "location"  # type: ignore[assignment]

    lgd_code: str = Field(primary_key=True, max_length=12)
    level: str = Field(index=True)            # state | district | block | gram_panchayat | village
    name: str
    name_local: str = ""
    parent_code: str | None = Field(default=None, foreign_key="location.lgd_code", index=True, max_length=12)
    updated_at: datetime = _stamp()


class CutoffSheet(SQLModel, table=True):
    """An existing group's balances on its cut-off date, read back row by row, verified by the
    CRP with two office bearers, then sealed as the opening "cut-off meeting"."""
    __tablename__ = "cutoff_sheet"  # type: ignore[assignment]

    id: str = _id()
    group_id: str = _ref("group")
    cutoff_date: date
    rows: str                                 # canonical JSON list (registry.cutoff_import)
    totals: str                               # canonical JSON
    sheet_hash: str
    confirmed: str = "[]"                     # JSON list of row numbers read back and confirmed
    status: str = "draft"                     # draft | verifying | verified | cancelled
    proposal_id: str | None = None
    meeting_id: str | None = Field(default=None, foreign_key="meeting.id", max_length=ID_LENGTH)
    imported_by: str
    created_at: datetime = _stamp()
    verified_at: datetime | None = _optional_stamp()
