"""registry over HTTP: profiles and their versions, LokOS approval and codes, federation links,
bylaws, bank accounts, LGD places, member profiles, name variants, the member directory and the
cut-off sheet. Thin: each route checks `can` and calls registry."""

import json
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from ..approvals.schemas import ProposalOut
from ..core.audit import audit
from ..core.database import SYSTEM, scoped_session
from ..core.errors import api_error, fail
from ..core.phrases import say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.aadhaar import aadhaar_status
from ..identity.models import Role
from ..identity.roles import grant_role, require
from ..registry import bank_accounts as banks
from ..registry import cutoff_import as cutoff
from ..registry.bylaws import bylaws_on, history, set_bylaws
from ..registry.locations import chain, find_location
from ..registry.members import (add_name_variant, member_directory, set_member_status, update_member,
                                variants_by_member)
from ..registry import profile_versions
from ..registry.models import BankAccount, Group, Member, ProfileConflict
from ..registry.schemas import (BankAccountIn, ConflictChoiceIn, ProfileConflictOut, BankAccountOut, BylawsIn, BylawsOut, CutoffIn, CutoffOut, CutoffRowOut,
                                DirectoryEntryOut, DirectoryOut, GroupCreateIn, GroupUpdateIn, LokosCodeIn,
                                MemberProfileIn, MemberProfileOut, MemberStatusIn, NoteIn, ParentIn, PlaceOut,
                                ProfileOut, SaidIn, VariantIn, VersionOut)
from ..registry.shg_vo_clf import (create_group, get_group, link_to_federation, missing_fields, profile_of,
                                   record_block_rejection, record_lokos_code, submit_for_approval, update_group,
                                   versions)
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, the_group, the_member, today
from .proposals import proposal_out

router = APIRouter()
CREATORS = ("crp", "bookkeeper")


# ---- Profiles --------------------------------------------------------------------------------

def _profile_out(session: Session, group: Group) -> ProfileOut:
    return ProfileOut(id=group.id, version=group.version, profile=profile_of(group),
                      missing=missing_fields(session, group),
                      place=[PlaceOut(**p.__dict__) for p in chain(session, group.lgd_code)] if group.lgd_code else [])


def _group(session: Session, person: Person, group_id: str, action: str = "manage_people") -> Group:
    group = get_group(session, group_id)
    require(session, person, action, group.id)
    return group


@router.post("/groups", response_model=ProfileOut)
def post_group(body: GroupCreateIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> ProfileOut:
    """A CRP or bookkeeper creates an SHG, VO or CLF profile in draft, and gets her role in it."""
    held = set(session.exec(select(Role.role).where(Role.person_id == person.id, Role.ended_at.is_(None))).all())  # type: ignore[union-attr]
    if not person.admin and not held & set(CREATORS):
        fail("not_allowed", "not_allowed", 403)
    values = body.model_dump(exclude_none=True, exclude={"kind"})
    if person.all_groups:
        group = create_group(session, values, kind=body.kind, created_by=person.id)
        audit(session, "group_created", person.id, group.id, {"kind": group.kind})
        session.commit()
        return _profile_out(session, group)
    # Her request cannot see a group that does not exist yet: create it, and her role in it, as the system.
    engine = session.get_bind()
    with scoped_session(engine, SYSTEM) as system:
        group = create_group(system, values, kind=body.kind, created_by=person.id)
        grant_role(system, person.id, group.id, next(r for r in CREATORS if r in held), granted_by=person.id,
                   resolution="created the profile")
        audit(system, "group_created", person.id, group.id, {"kind": group.kind})
        system.commit()
        return _profile_out(system, group)


@router.get("/groups/{group_id}", response_model=ProfileOut)
def get_profile(group_id: str, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> ProfileOut:
    return _profile_out(session, _group(session, person, group_id, "read_group"))


@router.patch("/groups/{group_id}", response_model=ProfileOut)
def patch_group(group_id: str, body: GroupUpdateIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> ProfileOut:
    group = _group(session, person, group_id)
    changes = body.model_dump(exclude_none=True, exclude={"reason"})
    update_group(session, group, changes, changed_by=person.id, reason=body.reason)
    audit(session, "group_updated", person.id, group.id, {"fields": sorted(changes), "version": group.version})
    session.commit()
    return _profile_out(session, group)


@router.get("/groups/{group_id}/versions", response_model=list[VersionOut])
def get_versions(group_id: str, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> list[VersionOut]:
    group = _group(session, person, group_id, "read_group")
    return [VersionOut(version=v.version, profile=json.loads(v.profile), reason=v.reason, changed_by=v.changed_by,
                       created_at=v.created_at) for v in versions(session, group.id)]


@router.post("/groups/{group_id}/submit", response_model=ProfileOut)
def post_submit(group_id: str, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> ProfileOut:
    """Ready for the block: LokOS's "uploaded"."""
    group = _group(session, person, group_id)
    submit_for_approval(session, group, submitted_by=person.id)
    audit(session, "group_submitted", person.id, group.id, {"version": group.version})
    session.commit()
    return _profile_out(session, group)


@router.post("/groups/{group_id}/rejection", response_model=ProfileOut)
def post_rejection(group_id: str, body: NoteIn, session: Session = Depends(get_session),
                   person: Person = Depends(current_person)) -> ProfileOut:
    group = _group(session, person, group_id)
    record_block_rejection(session, group, body.note, recorded_by=person.id)
    audit(session, "group_rejected_by_block", person.id, group.id)
    session.commit()
    return _profile_out(session, group)


@router.post("/groups/{group_id}/lokos-code", response_model=ProfileOut)
def post_group_code(group_id: str, body: LokosCodeIn, session: Session = Depends(get_session),
                    person: Person = Depends(current_person)) -> ProfileOut:
    """The block approved it in LokOS: keep its Group Code. Changing a code later needs an admin."""
    group = _group(session, person, group_id)
    before = group.lokos_code
    record_lokos_code(session, group, body.code, body.on, recorded_by=person.id, admin=person.admin)
    audit(session, "lokos_code_changed" if before else "lokos_code_recorded", person.id, group.id,
          {"before": before, "after": group.lokos_code})
    session.commit()
    return _profile_out(session, group)


@router.post("/groups/{group_id}/parent", response_model=ProfileOut)
def post_parent(group_id: str, body: ParentIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> ProfileOut:
    """Attach an SHG to its VO, or a VO to its CLF."""
    child = _group(session, person, group_id)
    parent = get_group(session, body.parent_id)
    link_to_federation(session, child, parent, linked_by=person.id)
    audit(session, "group_linked", person.id, child.id, {"parent": parent.id})
    session.commit()
    return _profile_out(session, child)


# ---- Bylaws ----------------------------------------------------------------------------------

def _bylaws_out(v) -> BylawsOut:
    return BylawsOut(version=v.version, effective_from=v.effective_from, rules=asdict(v.rules),
                     resolution=v.resolution)


@router.get("/groups/{group_id}/bylaws", response_model=list[BylawsOut])
def get_bylaws(group_id: str, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> list[BylawsOut]:
    group = _group(session, person, group_id, "read_group")
    return [_bylaws_out(v) for v in history(session, group.id)]


@router.get("/groups/{group_id}/bylaws/on", response_model=BylawsOut)
def get_bylaws_on(group_id: str, day: date, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> BylawsOut:
    group = _group(session, person, group_id, "read_group")
    return _bylaws_out(bylaws_on(session, group.id, day))


@router.post("/groups/{group_id}/bylaws", response_model=BylawsOut)
def post_bylaws(group_id: str, body: BylawsIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> BylawsOut:
    group = _group(session, person, group_id)
    version = set_bylaws(session, group.id, body.rules, effective_from=body.effective_from,
                         resolution=body.resolution, set_by=person.id)
    audit(session, "bylaws_set", person.id, group.id, {"version": version.version,
                                                       "from": version.effective_from.isoformat()})
    session.commit()
    return _bylaws_out(version)


# ---- Bank accounts ---------------------------------------------------------------------------

def _account_out(row: BankAccount) -> BankAccountOut:
    return BankAccountOut(**banks.view(row).__dict__)


@router.get("/groups/{group_id}/bank-accounts", response_model=list[BankAccountOut])
def get_accounts(group_id: str, member_id: str | None = None, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> list[BankAccountOut]:
    group = _group(session, person, group_id, "read_group")
    return [_account_out(a) for a in banks.accounts_of(session, group.id, member_id)]


@router.post("/groups/{group_id}/bank-accounts", response_model=BankAccountOut)
def post_account(group_id: str, body: BankAccountIn, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings),
                 person: Person = Depends(current_person)) -> BankAccountOut:
    group = _group(session, person, group_id)
    if body.member_id is not None and the_member(session, body.member_id).group_id != group.id:
        fail("unknown_member", "assistant_unknown_member", 422)
    row = banks.add_bank_account(session, settings, group.id, bank_name=body.bank_name, branch=body.branch,
                                 ifsc=body.ifsc, number=body.number, added_by=person.id, member_id=body.member_id,
                                 opened_on=body.opened_on, passbook_checked=body.passbook_checked)
    audit(session, "bank_account_added", person.id, row.id, {"member": row.member_id, "primary": row.is_primary})
    session.commit()
    return _account_out(row)


@router.post("/bank-accounts/{account_id}/primary", response_model=BankAccountOut)
def post_primary(account_id: str, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> BankAccountOut:
    row = session.get(BankAccount, account_id)
    if row is None:
        raise api_error("unknown_account", "bank_account_unknown", 404)
    require(session, person, "manage_people", row.group_id)
    banks.set_primary_account(session, row)
    audit(session, "bank_account_primary", person.id, row.id)
    session.commit()
    return _account_out(row)


# ---- LGD places ------------------------------------------------------------------------------

@router.get("/locations", response_model=list[PlaceOut])
def get_locations(q: str = "", codes: list[str] = Query(default=[]), level: str | None = None,
                  parent: str | None = None, limit: int = 50,
                  session: Session = Depends(get_session)) -> list[PlaceOut]:
    return [PlaceOut(**p.__dict__) for p in find_location(session, q, codes=codes or None, level=level,
                                                          parent_code=parent, limit=limit)]


# ---- Member profiles -------------------------------------------------------------------------

def _member_profile(session: Session, m: Member) -> MemberProfileOut:
    from ..voice.parse.names import person_from_row

    check = aadhaar_status(session, m.id)
    return MemberProfileOut(
        id=m.id, version=m.version, name_roman=m.name_roman, name_devanagari=person_from_row(m).name_devanagari,
        relation_name=m.relation_name, relation_type=m.relation_type, gender=m.gender, date_of_birth=m.date_of_birth,
        age_years=m.age_years, language=m.language, phones=json.loads(m.phones or "[]"),
        kyc_document_type=m.kyc_document_type, kyc_id_type=m.kyc_id_type,
        kyc_id_masked=f"XXXX{m.kyc_id_last4}" if m.kyc_id_last4 else "",
        aadhaar_verified=check.verified if check else None, insurance_type=m.insurance_type,
        insurance_valid_until=m.insurance_valid_until, cadre_category=m.cadre_category, cadre_role=m.cadre_role,
        nominee_name=m.nominee_name, nominee_relation=m.nominee_relation, photo_key=m.photo_key,
        joined_on=m.joined_on, left_on=m.left_on, status=m.status, status_reason=m.status_reason,
        settlement_pending=m.settlement_pending, lokos_code=m.lokos_code,
        name_variants=variants_by_member(session, m.group_id).get(m.id, []))


def _member(session: Session, person: Person, member_id: str, action: str = "manage_people") -> Member:
    member = the_member(session, member_id)
    require(session, person, action, member.group_id)
    return member


@router.get("/members/{member_id}/profile", response_model=MemberProfileOut)
def get_member_profile(member_id: str, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> MemberProfileOut:
    return _member_profile(session, _member(session, person, member_id, "read_group"))


@router.patch("/members/{member_id}/profile", response_model=MemberProfileOut)
def patch_member(member_id: str, body: MemberProfileIn, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings),
                 person: Person = Depends(current_person)) -> MemberProfileOut:
    member = _member(session, person, member_id)
    changes = body.model_dump(exclude_none=True, exclude={"name_roman", "name_devanagari", "base_version"})
    names = {k: v for k, v in (("name_roman", body.name_roman), ("name_devanagari", body.name_devanagari)) if v is not None}
    held = profile_versions.held_fields(session, member, {**changes, **names}, body.base_version)
    conflict = profile_versions.hold(session, member, held, body.base_version or 0, by=person.id) if held else None
    changed = _save_profile(session, settings, member, {k: v for k, v in changes.items() if k not in held},
                            {k: v for k, v in names.items() if k not in held}, by=person.id)
    audit(session, "member_updated", person.id, member.id, {"fields": sorted(changed), "held": sorted(held)})
    session.commit()
    out = _member_profile(session, member)
    out.conflict_id = conflict.id if conflict else None
    return out


def _save_profile(session: Session, settings: Settings, member, changes: dict, names: dict, *, by: str) -> list[str]:
    """Save: what changed becomes the next version, with its history (registry.profile_versions)."""
    return update_member(session, member, changes, settings=settings, name_roman=names.get("name_roman"),
                         name_devanagari=names.get("name_devanagari"), changed_by=by)


@router.get("/profile-conflicts", response_model=list[ProfileConflictOut])
def list_profile_conflicts(status: str = "open", session: Session = Depends(get_session),
                           person: Person = Depends(current_person)) -> list[ProfileConflictOut]:
    """Two edits to the same field of a member's profile, waiting for a person to choose."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    out = []
    for c in profile_versions.conflicts_of(session, group.id, None if status == "all" else status):
        m = session.get(Member, c.member_id)
        out.append(ProfileConflictOut(id=c.id, member_id=c.member_id, member_name=m.name_roman if m else "",
                                      base_version=c.base_version, fields=json.loads(c.fields), status=c.status,
                                      created_at=c.created_at))
    return out


@router.post("/profile-conflicts/{conflict_id}/resolve", response_model=MemberProfileOut)
def resolve_profile_conflict(conflict_id: str, body: ConflictChoiceIn, session: Session = Depends(get_session),
                             settings: Settings = Depends(get_settings),
                             person: Person = Depends(current_person)) -> MemberProfileOut:
    """`resolve_conflict`: keep the current values, or take the proposed ones (a new version, with history)."""
    conflict = session.get(ProfileConflict, conflict_id)
    if conflict is None:
        raise api_error("not_found", "profile_conflict_unknown", 404)
    require(session, person, "manage_people", conflict.group_id)

    def apply(member, values: dict) -> None:
        names = {k: values.pop(k) for k in ("name_roman", "name_devanagari") if k in values}
        _save_profile(session, settings, member, values, names, by=person.id)

    profile_versions.resolve(session, conflict, body.keep, by=person.id, apply=apply)
    member = session.get(Member, conflict.member_id)
    session.commit()
    return _member_profile(session, member)


@router.post("/members/{member_id}/status", response_model=MemberProfileOut)
def post_member_status(member_id: str, body: MemberStatusIn, session: Session = Depends(get_session),
                       settings: Settings = Depends(get_settings),
                       person: Person = Depends(current_person)) -> MemberProfileOut:
    member = _member(session, person, member_id)
    set_member_status(session, member, body.status, reason=body.reason, on=body.on or today(settings),
                      changed_by=person.id)
    audit(session, "member_status", person.id, member.id, {"status": member.status,
                                                           "settlement_pending": member.settlement_pending})
    session.commit()
    return _member_profile(session, member)


@router.post("/members/{member_id}/name-variants", response_model=MemberProfileOut)
def post_variant(member_id: str, body: VariantIn, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> MemberProfileOut:
    member = _member(session, person, member_id, "run_meeting")
    add_name_variant(session, member, body.text, added_by=person.id)
    session.commit()
    return _member_profile(session, member)


@router.post("/members/{member_id}/lokos-code", response_model=MemberProfileOut)
def post_member_code(member_id: str, body: LokosCodeIn, session: Session = Depends(get_session),
                     person: Person = Depends(current_person)) -> MemberProfileOut:
    member = _member(session, person, member_id)
    before = member.lokos_code
    record_lokos_code(session, member, body.code, body.on, recorded_by=person.id, admin=person.admin)
    audit(session, "lokos_code_changed" if before else "lokos_code_recorded", person.id, member.id,
          {"before": before, "after": member.lokos_code})
    session.commit()
    return _member_profile(session, member)


@router.get("/directory", response_model=DirectoryOut)
def get_directory(session: Session = Depends(get_session)) -> DirectoryOut:
    """Members for the phone's offline name matching. Re-download when `version` changes."""
    version, entries = member_directory(session, the_group(session).id)
    return DirectoryOut(version=version, members=[DirectoryEntryOut(**e.__dict__) for e in entries])


# ---- Cut-off sheet ---------------------------------------------------------------------------

def _cutoff_out(sheet) -> CutoffOut:
    done = set(json.loads(sheet.confirmed))
    return CutoffOut(id=sheet.id, status=sheet.status, cutoff_date=sheet.cutoff_date, sheet_hash=sheet.sheet_hash,
                     totals=json.loads(sheet.totals), totals_line=phrase(cutoff.totals_line(sheet)),
                     rows=[CutoffRowOut(**r, confirmed=r["row"] in done, line=phrase(cutoff.row_line(r)))
                           for r in cutoff.rows_of(sheet)],
                     proposal_id=sheet.proposal_id, meeting_id=sheet.meeting_id)


def _sheet(session: Session, person: Person, sheet_id: str):
    sheet = cutoff.get_sheet(session, sheet_id)
    require(session, person, "manage_people", sheet.group_id)
    return sheet


@router.post("/cutoff-sheets", response_model=CutoffOut)
def post_cutoff(body: CutoffIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> CutoffOut:
    """An existing group's balances from its paper books, to be read back row by row."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    sheet = cutoff.import_cutoff_sheet(session, group.id, body.rows, cutoff_date=body.cutoff_date,
                                       imported_by=person.id, earnings=body.earnings)
    audit(session, "cutoff_imported", person.id, sheet.id, {"rows": len(body.rows)})
    session.commit()
    return _cutoff_out(sheet)


@router.get("/cutoff-sheets/{sheet_id}", response_model=CutoffOut)
def get_cutoff(sheet_id: str, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> CutoffOut:
    return _cutoff_out(_sheet(session, person, sheet_id))


@router.post("/cutoff-sheets/{sheet_id}/rows/{row}/confirm", response_model=CutoffOut)
def post_confirm_row(sheet_id: str, row: int, body: SaidIn, session: Session = Depends(get_session),
                     person: Person = Depends(current_person)) -> CutoffOut:
    sheet = _sheet(session, person, sheet_id)
    cutoff.confirm_row(session, sheet, row, body.said)
    session.commit()
    return _cutoff_out(sheet)


@router.post("/cutoff-sheets/{sheet_id}/submit", response_model=ProposalOut)
def post_submit_cutoff(sheet_id: str, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> ProposalOut:
    """Every row confirmed: the CRP and two office bearers sign; the books then get the balances."""
    sheet = _sheet(session, person, sheet_id)
    p = cutoff.submit_cutoff(session, sheet, requested_by=person.id)
    audit(session, "cutoff_submitted", person.id, sheet.id, {"proposal": p.id})
    session.commit()
    return proposal_out(session, p)


@router.post("/cutoff-sheets/{sheet_id}/cancel", response_model=PhraseOut)
def post_cancel_cutoff(sheet_id: str, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> PhraseOut:
    sheet = _sheet(session, person, sheet_id)
    cutoff.cancel_sheet(session, sheet)
    session.commit()
    return phrase(say("cutoff_cancelled"))
