"""Member profiles, their spoken name variants, their status, and the directory the phone caches.

Nothing about her is saved before her spoken consent: `add_member` checks her "haan" to the
notice (identity.consent) first, and saves the consent with her profile in one transaction. Her
Aadhaar number is never taken; only the result of an Aadhaar check is kept (identity.aadhaar).
A KYC "Other ID" number is kept only encrypted, with its last four characters for display.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlmodel import Session, select

from ..core.crypto import seal_field
from ..core.errors import api_error, fail
from ..core.hashing import canonical_json, sha256_hex
from ..core.settings import Settings
from ..core.time import today
from .models import Member, NameVariant

GENDERS = ("female", "male", "other")
RELATIONS = ("", "husband", "father", "mother", "other")
STATUSES = ("active", "inactive", "left", "deceased")
LEAVING = ("left", "deceased")
LANGUAGES = ("hi",)
REFUSED_ID_TYPES = ("aadhaar", "aadhar", "uid")
_PHONE = re.compile(r"^[6-9]\d{9}$")
PROFILE_FIELDS = ("relation_name", "relation_type", "gender", "date_of_birth", "age_years", "language", "phones",
                  "kyc_document_type", "kyc_id_type", "kyc_id_number", "insurance_type", "insurance_valid_until",
                  "cadre_category", "cadre_role", "nominee_name", "nominee_relation", "photo_key", "joined_on")
TEXT_LIMIT = 80


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())[:TEXT_LIMIT]


def _check_profile(values: dict[str, Any]) -> None:
    unknown = set(values) - set(PROFILE_FIELDS)
    if unknown:
        fail("profile_value", "profile_value", 422)
    if values.get("gender") is not None and values["gender"] not in GENDERS:
        fail("profile_value", "profile_value", 422)
    if values.get("relation_type") is not None and values["relation_type"] not in RELATIONS:
        fail("profile_value", "profile_value", 422)
    if values.get("language") is not None and values["language"] not in LANGUAGES:
        fail("profile_value", "profile_value", 422)
    born = values.get("date_of_birth")
    if born is not None and (born >= today() or born.year < 1900):
        fail("profile_value", "profile_value", 422)
    age = values.get("age_years")
    if age is not None and (isinstance(age, bool) or not isinstance(age, int) or not 14 <= age <= 110):
        fail("profile_value", "profile_value", 422)
    phones = values.get("phones")
    if phones is not None and (not isinstance(phones, list) or not all(_PHONE.match(str(p)) for p in phones)):
        fail("member_phone", "member_phone", 422)
    if _text(values.get("kyc_id_type")).lower() in REFUSED_ID_TYPES:
        fail("aadhaar_number_refused", "aadhaar_number_refused", 422)
    number = values.get("kyc_id_number")
    if number is not None and number != "":
        clean = "".join(str(number).split())
        if not clean.isalnum() or not 4 <= len(clean) <= 20:
            fail("profile_value", "profile_value", 422)
        if clean.isdigit() and len(clean) == 12:          # looks like an Aadhaar number: never taken
            fail("aadhaar_number_refused", "aadhaar_number_refused", 422)


def _apply(member: Member, values: dict[str, Any], settings: Settings | None) -> list[str]:
    """Set the fields; returns the names that changed (never their values, for the audit row)."""
    changed = []
    for name, value in values.items():
        if name == "kyc_id_number":
            clean = "".join(str(value or "").split()).upper()
            if not clean:
                if member.kyc_id_sealed is not None:
                    member.kyc_id_sealed, member.kyc_id_last4 = None, ""
                    changed.append(name)
                continue
            if settings is None:
                raise api_error("key_not_set", "field_key_not_set", 503)
            member.kyc_id_sealed = seal_field(settings, clean.encode(), f"member_kyc:{member.id}")
            member.kyc_id_last4 = clean[-4:]
            changed.append(name)
            continue
        if name == "phones":
            value = json.dumps(sorted(set(str(p) for p in value)))
        elif isinstance(value, str) and name != "photo_key":
            value = _text(value)
        if getattr(member, name) != value:
            setattr(member, name, value)
            changed.append(name)
    return changed


def add_member(session: Session, group_id: str, name_roman: str, *, consent: dict[str, Any], added_by: str,
               name_devanagari: str = "", variants: list[str] | None = None, profile: dict[str, Any] | None = None,
               settings: Settings | None = None) -> Member:
    """Add a member after her spoken consent. Her consent to keep_records is required."""
    from ..identity.consent import check_answer, record_consent
    from ..voice.parse.names import roman_to_devanagari

    purposes, said = check_answer(list(consent.get("purposes") or []), str(consent.get("said") or ""),
                                  notice_version=str(consent.get("notice_version") or ""),
                                  language=str(consent.get("language") or "hi"))
    if "keep_records" not in purposes:
        fail("consent_missing", "consent_missing", 403)
    profile = dict(profile or {})
    _check_profile(profile)
    roman = " ".join(name_roman.split())
    if not roman:
        fail("name_required", "person_name_required", 422)
    others = session.exec(select(Member).where(Member.group_id == group_id)).all()
    if any(m.name_roman.lower() == roman.lower() for m in others):
        fail("duplicate_member", "member_duplicate", 409, name=(roman, roman))
    devanagari = " ".join(name_devanagari.split()) or roman_to_devanagari(roman) or roman
    member = Member(group_id=group_id, name_roman=roman, name_devanagari=devanagari,
                    joined_on=profile.pop("joined_on", None) or today())
    session.add(member)
    session.flush()
    _apply(member, profile, settings)
    session.add(member)
    session.flush()
    record_consent(session, member, purposes, said, recorded_by=added_by,
                   notice_version=str(consent.get("notice_version")), language=str(consent.get("language") or "hi"))
    for text in [roman.lower(), *(variants or [])]:
        add_name_variant(session, member, text, added_by=added_by, quiet=True)
    return member


def update_member(session: Session, member: Member, changes: dict[str, Any], *, settings: Settings | None = None,
                  name_roman: str | None = None, name_devanagari: str | None = None,
                  changed_by: str = "system") -> list[str]:
    """Change her profile. Returns the changed field names (for the audit row, without values). What
    changed becomes the profile's next version, with its history (registry.profile_versions)."""
    from .profile_versions import record_change, snapshot

    _check_profile(changes)
    before = snapshot(member, [*changes, *(n for n, v in (("name_roman", name_roman),
                                                           ("name_devanagari", name_devanagari)) if v is not None)])
    changed = _apply(member, changes, settings)
    if name_roman is not None:
        roman = " ".join(name_roman.split())
        if not roman:
            fail("name_required", "person_name_required", 422)
        clash = session.exec(select(Member).where(Member.group_id == member.group_id, Member.id != member.id)).all()
        if any(m.name_roman.lower() == roman.lower() for m in clash):
            fail("duplicate_member", "member_duplicate", 409, name=(roman, roman))
        if roman != member.name_roman:
            member.name_roman = roman
            changed.append("name_roman")
    if name_devanagari is not None and " ".join(name_devanagari.split()) not in ("", member.name_devanagari):
        member.name_devanagari = " ".join(name_devanagari.split())
        changed.append("name_devanagari")
    session.add(member)
    session.flush()
    record_change(session, member, before, by=changed_by)
    return changed


def set_member_status(session: Session, member: Member, status: str, *, reason: str, on: date,
                      changed_by: str) -> Member:
    """Active, inactive, left or deceased. Leaving (or a death) marks her settlement as due."""
    from ..identity.roles import OFFICE_BEARER_ROLES
    from ..identity.models import Role
    from ..ledger.positions import position_of

    if status not in STATUSES:
        fail("profile_value", "profile_value", 422)
    clean = " ".join(reason.split())[:300]
    if status != "active" and not clean:
        fail("reason_required", "member_status_reason", 422)
    if member.status == "deceased":
        fail("member_deceased", "member_deceased", 409)
    if status in LEAVING:
        holds = session.exec(select(Role).where(Role.member_id == member.id, Role.group_id == member.group_id,
                                                Role.role.in_(OFFICE_BEARER_ROLES),  # type: ignore[attr-defined]
                                                Role.ended_at.is_(None))).first()  # type: ignore[union-attr]
        if holds is not None:
            fail("member_is_office_bearer", "member_is_office_bearer", 409)
        position = position_of(session, member.group_id, member.id)
        member.settlement_pending = bool(position.savings_total or position.loan)
        member.left_on = on
    else:
        member.left_on, member.settlement_pending = None, False
    member.status, member.status_reason = status, clean
    session.add(member)
    session.flush()
    return member


def settlement_done(session: Session, member_id: str) -> None:
    """Her final account is settled (ledger.settle_member's executor): nothing more is due."""
    member = session.get(Member, member_id)
    if member is not None and member.settlement_pending:
        member.settlement_pending = False
        session.add(member)
        session.flush()


ERASED_ROMAN, ERASED_DEVANAGARI = "Erased member", "हटाया गया सदस्य"
ERASED_FIELDS = ("name_roman", "name_devanagari", "relation_name", "relation_type", "date_of_birth", "age_years",
                 "phones", "kyc_document_type", "kyc_id_type", "kyc_id_sealed", "kyc_id_last4", "insurance_type",
                 "insurance_valid_until", "cadre_category", "cadre_role", "nominee_name", "nominee_relation",
                 "photo_key", "status_reason")


def erase_member(session: Session, member: Member) -> dict[str, int | list[str]]:
    """Her personal details, for good: what trust.data_rights runs once she has left, been settled
    and two office bearers approved. Kept: her id, which her money records carry; her status and
    dates, gender, language and LokOS code, which the group's books and LokOS still need. Her
    name variants go too. Returns what was erased (field names and counts, never values)."""
    member.name_roman = f"{ERASED_ROMAN} {member.id[-4:]}"
    member.name_devanagari = ERASED_DEVANAGARI
    member.relation_name = member.relation_type = ""
    member.date_of_birth, member.age_years = None, None
    member.phones = "[]"
    member.kyc_document_type = member.kyc_id_type = member.kyc_id_last4 = ""
    member.kyc_id_sealed = None
    member.insurance_type, member.insurance_valid_until = "", None
    member.cadre_category = member.cadre_role = ""
    member.nominee_name = member.nominee_relation = ""
    member.photo_key = None
    member.status_reason = ""
    session.add(member)
    variants = session.exec(select(NameVariant).where(NameVariant.member_id == member.id)).all()
    for v in variants:
        session.delete(v)
    session.flush()
    return {"fields": list(ERASED_FIELDS), "name_variants": len(variants)}


def _variant_text(text: str) -> str:
    return " ".join(text.split())[:60]


def add_name_variant(session: Session, member: Member, text: str, *, added_by: str,
                     quiet: bool = False) -> NameVariant | None:
    """Teach the name matcher another spelling of her name. Refused if it is another member's."""
    clean = _variant_text(text)
    if not clean:
        fail("name_required", "person_name_required", 422)
    key = clean.lower()
    mine = session.exec(select(NameVariant).where(NameVariant.member_id == member.id)).all()
    if any(v.text.lower() == key for v in mine):
        if quiet:
            return None
        fail("name_variant_known", "name_variant_known", 409)
    others = session.exec(select(Member).where(Member.group_id == member.group_id, Member.id != member.id)).all()
    other_ids = [m.id for m in others]
    taken = {m.name_roman.lower() for m in others} | {m.name_devanagari for m in others}
    if other_ids:
        taken |= {v.text.lower() for v in session.exec(select(NameVariant).where(
            NameVariant.member_id.in_(other_ids))).all()}  # type: ignore[attr-defined]
    if key in taken or clean in taken:
        if quiet:
            return None
        fail("name_variant_clash", "name_variant_clash", 409)
    row = NameVariant(group_id=member.group_id, member_id=member.id, text=clean, added_by=added_by)
    session.add(row)
    session.flush()
    return row


def variants_by_member(session: Session, group_id: str) -> dict[str, list[str]]:
    """Every member's name variants, for the voice name matcher."""
    out: dict[str, list[str]] = {}
    for v in session.exec(select(NameVariant).where(NameVariant.group_id == group_id)
                          .order_by(NameVariant.created_at, NameVariant.id)).all():
        out.setdefault(v.member_id, []).append(v.text)
    return out


@dataclass(frozen=True)
class DirectoryEntry:
    member_id: str
    name_roman: str
    name_devanagari: str
    variants: list[str]
    photo_key: str | None
    roles: list[str]
    status: str
    lokos_code: str | None


def members_of(session: Session, group_id: str) -> list[Member]:
    """Every member of the group, those who left included, in the order they were added."""
    return list(session.exec(select(Member).where(Member.group_id == group_id).order_by(Member.id)).all())


def member_directory(session: Session, group_id: str) -> tuple[str, list[DirectoryEntry]]:
    """Members for the phone's offline name matching: (version, entries). The version is a hash,
    so the phone re-downloads only when something changed."""
    from ..identity.models import Role
    from ..voice.parse.names import person_from_row

    variants = variants_by_member(session, group_id)
    roles: dict[str, list[str]] = {}
    for r in session.exec(select(Role).where(Role.group_id == group_id, Role.ended_at.is_(None))).all():  # type: ignore[union-attr]
        if r.member_id:
            roles.setdefault(r.member_id, []).append(r.role)
    entries = []
    for m in session.exec(select(Member).where(Member.group_id == group_id).order_by(Member.id)).all():
        entries.append(DirectoryEntry(m.id, m.name_roman, person_from_row(m).name_devanagari, variants.get(m.id, []),
                                      m.photo_key, sorted(roles.get(m.id, [])), m.status, m.lokos_code))
    version = sha256_hex(canonical_json([e.__dict__ for e in entries]))[:16]
    return version, entries
