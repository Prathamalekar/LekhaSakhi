"""identity over HTTP: people and their roles, phones, consent, voice-line PINs, voice match,
Aadhaar checks and lost-phone recovery. Thin: each route checks `can` and calls identity."""

import base64
import binascii

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session, select

from ..approvals.schemas import ProposalOut
from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.phrases import count_line, say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.aadhaar import aadhaar_check
from ..identity.consent import NOTICE_VERSION, PURPOSES, latest, notice_lines, record_consent, withdraw_consent
from ..identity.devices import GROUP_PHONE, bind_device, get_device, request_device_revocation
from ..identity.enrolment import make_enrolment
from ..identity.models import Consent, Device, PersonRecord, Recovery, Role
from ..identity.pins import check_pin, set_pin, tries_left
from ..identity.recovery import begin_recovery, finish_recovery, get_recovery
from ..identity.roles import (OFFICE_BEARER_ROLES, end_role, grant_role, own_members, register_person, require,
                              roles_of)
from ..identity.schemas import (AadhaarIn, AadhaarOut, ConsentIn, ConsentOut, ConsentsOut, DeviceIn, DeviceOut,
                                EnrolmentIn, EnrolmentOut,
                                MeDeviceOut, MeFederationOut, MeOut, NoticeOut, PersonIn, PinCheckOut, PinIn, ReasonIn,
                                RecoveryFinishIn, RecoveryIn, RecoveryOut, RoleIn, RoleOut, VoiceCheckOut,
                                VoiceClipIn, VoiceEnrolIn, VoiceprintOut, WithdrawIn)
from ..identity.voice import check_voice, enrol_voice
from ..models import Group
from ..schemas import PhraseOut
from .common import get_session, get_settings, name_of, phrase, the_group, the_member
from .proposals import proposal_out

router = APIRouter()


def _provider(request: Request, name: str):
    """An optional outside service (Play Integrity, a speaker model, an Aadhaar partner), or None."""
    return getattr(request.app.state, name, None)


# ---- People and roles ------------------------------------------------------------------------

def _role_out(session: Session, r: Role) -> RoleOut:
    person = session.get(PersonRecord, r.person_id)
    return RoleOut(id=r.id, person_id=r.person_id, name=person.name if person else "", role=r.role,
                   member_id=r.member_id, started_at=r.started_at, ended_at=r.ended_at)


@router.get("/me", response_model=MeOut)
def me(session: Session = Depends(get_session), person: Person = Depends(current_person)) -> MeOut:
    """Who is signed in, in which group, as which member, with which roles, on which phone."""
    group = session.exec(select(Group).where(Group.kind == "shg").order_by(Group.id)).first()
    roles = sorted(roles_of(session, person.id, group.id)) if group else []
    members = sorted(own_members(session, person.id, group.id)) if group else []
    device = MeDeviceOut(id=person.device_id, kind=person.device_kind or "personal") if person.device_id else None
    served = session.exec(select(Group).where(Group.kind.in_(("vo", "clf")))  # type: ignore[attr-defined]
                          .order_by(Group.name, Group.id)).all()
    federations = [MeFederationOut(group_id=g.id, name=g.name, kind=g.kind,
                                   roles=sorted(roles_of(session, person.id, g.id)))
                   for g in served if person.admin or g.id in person.group_ids]
    return MeOut(person_id=person.id, name=person.name, group_id=group.id if group else None,
                 member_id=members[0] if members else None, roles=roles, admin=person.admin, device=device,
                 federations=[f for f in federations if f.roles or person.admin])


@router.post("/people", response_model=dict[str, str])
def add_person(body: PersonIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> dict[str, str]:
    """A person who can sign in: a bookkeeper or CRP. Give her a role next, or no one can see her."""
    require(session, person, "manage_people", the_group(session).id)
    record = register_person(session, body.name, body.phone)
    session.commit()
    return {"id": record.id, "name": record.name}


@router.get("/roles", response_model=list[RoleOut])
def list_roles(session: Session = Depends(get_session)) -> list[RoleOut]:
    """Everyone with a role in the group today."""
    group = the_group(session)
    rows = session.exec(select(Role).where(Role.group_id == group.id, Role.ended_at.is_(None))  # type: ignore[union-attr]
                        .order_by(Role.started_at)).all()
    return [_role_out(session, r) for r in rows]


@router.post("/people/{person_id}/roles", response_model=RoleOut)
def add_role(person_id: str, body: RoleIn, session: Session = Depends(get_session),
             person: Person = Depends(current_person)) -> RoleOut:
    """Make her a bookkeeper, a CRP or a member-user. Office bearers change through /office-bearers."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    if body.role in OFFICE_BEARER_ROLES:
        fail("use_office_bearers", "role_use_office_bearers", 409)
    if body.member_id is not None:
        the_member(session, body.member_id)
    role = grant_role(session, person_id, group.id, body.role, granted_by=person.id, member_id=body.member_id,
                      resolution=body.resolution)
    audit(session, "role_granted", person.id, person_id, {"role": body.role, "group": group.id})
    session.commit()
    return _role_out(session, role)


@router.post("/roles/{role_id}/end", response_model=RoleOut)
def finish_role(role_id: str, session: Session = Depends(get_session),
                person: Person = Depends(current_person)) -> RoleOut:
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    role = session.get(Role, role_id)
    if role is None or role.group_id != group.id or role.ended_at is not None:
        raise api_error("unknown_role", "role_unknown", 404)
    if role.role in OFFICE_BEARER_ROLES:
        fail("use_office_bearers", "role_use_office_bearers", 409)
    end_role(session, role, ended_by=person.id)
    audit(session, "role_ended", person.id, role.person_id, {"role": role.role, "group": group.id})
    session.commit()
    return _role_out(session, role)


# ---- Phones ----------------------------------------------------------------------------------

def device_out(d: Device) -> DeviceOut:
    return DeviceOut(id=d.id, person_id=d.person_id, kind=d.kind, group_id=d.group_id, label=d.label,
                     app_version=d.app_version, integrity=d.integrity, bound_at=d.bound_at, revoked_at=d.revoked_at)


@router.post("/devices", response_model=DeviceOut)
def add_device(body: DeviceIn, request: Request, session: Session = Depends(get_session),
               person: Person = Depends(current_person)) -> DeviceOut:
    """Bind a phone: her own (she or a people manager), or the group phone (a people manager)."""
    group = the_group(session)
    if body.kind == GROUP_PHONE or body.person_id != person.id:
        require(session, person, "manage_people", group.id)
    if session.get(PersonRecord, body.person_id) is None:
        fail("unknown_person", "person_unknown", 404)
    device = bind_device(session, body.person_id, body.public_key, body.app_version, bound_by=person.id,
                         kind=body.kind, group_id=group.id, label=body.label, integrity_token=body.integrity_token,
                         checker=_provider(request, "integrity_checker"))
    audit(session, "device_bound", person.id, device.id, {"person": device.person_id, "kind": device.kind})
    session.commit()
    return device_out(device)


@router.post("/enrolments", response_model=EnrolmentOut)
def make_code(body: EnrolmentIn, session: Session = Depends(get_session),
              person: Person = Depends(current_person)) -> EnrolmentOut:
    """An 8-digit code that binds her new phone (or the group phone) without a token: one use,
    15 minutes. The phone redeems it at POST /enrolments/redeem."""
    group = the_group(session)
    row, code = make_enrolment(session, body.person_id, body.kind, group_id=group.id, created_by=person.id)
    audit(session, "enrolment_made", person.id, row.id, {"person": row.person_id, "kind": row.kind})
    session.commit()
    return EnrolmentOut(id=row.id, code=code, person_id=row.person_id, kind=row.kind, expires_at=row.expires_at)


@router.get("/devices", response_model=list[DeviceOut])
def list_devices(person_id: str | None = None, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> list[DeviceOut]:
    group = the_group(session)
    if person_id != person.id:
        require(session, person, "manage_people", group.id)
    query = select(Device).order_by(Device.bound_at)
    if person_id is not None:
        query = query.where(Device.person_id == person_id)
    return [device_out(d) for d in session.exec(query).all()]


@router.post("/devices/{device_id}/revocations", response_model=ProposalOut)
def ask_to_revoke(device_id: str, body: ReasonIn, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> ProposalOut:
    """A lost phone: two office bearers and the CRP sign to retire it."""
    group = the_group(session)
    if get_device(session, device_id).person_id != person.id:
        require(session, person, "manage_people", group.id)
    p = request_device_revocation(session, group.id, device_id, body.reason, requested_by=person.id)
    audit(session, "device_revocation_requested", person.id, device_id, {"proposal": p.id})
    session.commit()
    return proposal_out(session, p)


# ---- Consent ---------------------------------------------------------------------------------

@router.get("/consent-notice", response_model=NoticeOut)
def consent_notice() -> NoticeOut:
    """What is read to her before she says "haan", and its version."""
    return NoticeOut(version=NOTICE_VERSION, purposes=list(PURPOSES), lines=[phrase(x) for x in notice_lines()])


def _consents_out(session: Session, member_id: str) -> ConsentsOut:
    now_ = latest(session, member_id)
    answers = session.exec(select(Consent).where(Consent.member_id == member_id)
                           .order_by(Consent.created_at, Consent.id)).all()
    return ConsentsOut(member_id=member_id, notice_version=NOTICE_VERSION,
                       given=[p for p in PURPOSES if p in now_ and now_[p].action == "given"],
                       answers=[ConsentOut(purpose=a.purpose, action=a.action, notice_version=a.notice_version,
                                           language=a.language, said=a.said, created_at=a.created_at)
                                for a in answers])


@router.get("/members/{member_id}/consents", response_model=ConsentsOut)
def member_consents(member_id: str, session: Session = Depends(get_session)) -> ConsentsOut:
    return _consents_out(session, the_member(session, member_id).id)


@router.post("/members/{member_id}/consents", response_model=ConsentsOut)
def give_consent(member_id: str, body: ConsentIn, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)) -> ConsentsOut:
    member = the_member(session, member_id)
    require(session, person, "manage_people", member.group_id)
    record_consent(session, member, body.purposes, body.said, recorded_by=person.id,
                   notice_version=body.notice_version, language=body.language)
    audit(session, "consent_given", person.id, member.id, {"purposes": sorted(set(body.purposes)),
                                                            "notice": body.notice_version})
    session.commit()
    return _consents_out(session, member.id)


@router.post("/members/{member_id}/consents/{purpose}/withdraw", response_model=ConsentsOut)
def take_back_consent(member_id: str, purpose: str, body: WithdrawIn, session: Session = Depends(get_session),
                      person: Person = Depends(current_person)) -> ConsentsOut:
    member = the_member(session, member_id)
    require(session, person, "manage_people", member.group_id)
    withdraw_consent(session, member, purpose, recorded_by=person.id, said=body.said)
    audit(session, "consent_withdrawn", person.id, member.id, {"purpose": purpose, "data_rights": "requested"})
    session.commit()
    return _consents_out(session, member.id)


# ---- PIN for the voice line ------------------------------------------------------------------

@router.put("/members/{member_id}/pin", response_model=PhraseOut)
def put_pin(member_id: str, body: PinIn, session: Session = Depends(get_session),
            person: Person = Depends(current_person)) -> PhraseOut:
    member = the_member(session, member_id)
    require(session, person, "manage_people", member.group_id)
    set_pin(session, member, body.pin, set_by=person.id)
    audit(session, "pin_set", person.id, member.id)
    session.commit()
    return phrase(say("pin_set", name=name_of(member)))


@router.post("/members/{member_id}/pin/check", response_model=PinCheckOut)
def post_pin_check(member_id: str, body: PinIn, session: Session = Depends(get_session),
                   person: Person = Depends(current_person)) -> PinCheckOut:
    member = the_member(session, member_id)
    require(session, person, "run_meeting", member.group_id)
    ok = check_pin(session, member, body.pin)
    left = tries_left(session, member.id)
    if not ok:
        audit(session, "pin_wrong", person.id, member.id, {"locked": left == 0})
    session.commit()
    line = say("pin_ok") if ok else (say("pin_locked") if left == 0 else say("pin_wrong", count=count_line(left)))
    return PinCheckOut(ok=ok, tries_left=left, line=phrase(line))


# ---- Voice match (advisory) -------------------------------------------------------------------

def _audio(text: str) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        fail("voice_clip_size", "voice_clip_size", 422)


@router.post("/members/{member_id}/voiceprint", response_model=VoiceprintOut)
def post_voiceprint(member_id: str, body: VoiceEnrolIn, request: Request, session: Session = Depends(get_session),
                    settings: Settings = Depends(get_settings),
                    person: Person = Depends(current_person)) -> VoiceprintOut:
    member = the_member(session, member_id)
    require(session, person, "manage_people", member.group_id)
    row = enrol_voice(session, member, [_audio(c) for c in body.clips], _provider(request, "voice_model"),
                      settings, enrolled_by=person.id)
    audit(session, "voice_enrolled", person.id, member.id, {"samples": row.samples, "model": row.model})
    session.commit()
    return VoiceprintOut(member_id=member.id, model=row.model, samples=row.samples, enrolled_at=row.enrolled_at,
                         line=phrase(say("voice_enrolled", name=name_of(member))))


@router.post("/members/{member_id}/voiceprint/check", response_model=VoiceCheckOut)
def post_voice_check(member_id: str, body: VoiceClipIn, request: Request, session: Session = Depends(get_session),
                     settings: Settings = Depends(get_settings),
                     person: Person = Depends(current_person)) -> VoiceCheckOut:
    member = the_member(session, member_id)
    require(session, person, "run_meeting", member.group_id)
    result = check_voice(session, member, _audio(body.clip), _provider(request, "voice_model"), settings)
    line = say("voice_matches") if result.matches else say("voice_not_sure")
    return VoiceCheckOut(score=result.score, live=result.live, matches=result.matches, advisory=True,
                         line=phrase(line))


# ---- Aadhaar check through a partner ---------------------------------------------------------

@router.post("/members/{member_id}/aadhaar-check", response_model=AadhaarOut)
def post_aadhaar_check(member_id: str, body: AadhaarIn, request: Request, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> AadhaarOut:
    member = the_member(session, member_id)
    require(session, person, "manage_people", member.group_id)
    row = aadhaar_check(session, member, body.token, body.method, _provider(request, "aadhaar_partner"),
                        checked_by=person.id)
    audit(session, "aadhaar_checked", person.id, member.id, {"verified": row.verified, "method": row.method})
    session.commit()
    line = say("aadhaar_verified" if row.verified else "aadhaar_not_verified", name=name_of(member))
    return AadhaarOut(verified=row.verified, method=row.method, reference=row.reference, partner=row.partner,
                      checked_at=row.checked_at, line=phrase(line))


# ---- Lost-phone recovery ---------------------------------------------------------------------

def _recovery_out(case: Recovery) -> RecoveryOut:
    return RecoveryOut(id=case.id, person_id=case.person_id, proposal_id=case.proposal_id, reason=case.reason,
                       created_at=case.created_at, approved_at=case.approved_at, finished_at=case.finished_at,
                       new_device_id=case.new_device_id)


@router.post("/recoveries", response_model=RecoveryOut)
def post_recovery(body: RecoveryIn, session: Session = Depends(get_session),
                  person: Person = Depends(current_person)) -> RecoveryOut:
    """Her phone is lost: two office bearers and the CRP must sign before her old keys are revoked."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    case = begin_recovery(session, group.id, body.person_id, body.reason, requested_by=person.id)
    audit(session, "recovery_requested", person.id, body.person_id, {"recovery": case.id})
    session.commit()
    return _recovery_out(case)


@router.get("/recoveries/{recovery_id}", response_model=RecoveryOut)
def get_one_recovery(recovery_id: str, session: Session = Depends(get_session)) -> RecoveryOut:
    return _recovery_out(get_recovery(session, recovery_id))


@router.post("/recoveries/{recovery_id}/finish", response_model=DeviceOut)
def post_finish_recovery(recovery_id: str, body: RecoveryFinishIn, request: Request,
                         session: Session = Depends(get_session),
                         person: Person = Depends(current_person)) -> DeviceOut:
    """Bind her new phone once the case is approved."""
    require(session, person, "manage_people", the_group(session).id)
    device = finish_recovery(session, recovery_id, body.public_key, body.app_version, finished_by=person.id,
                             label=body.label, integrity_token=body.integrity_token,
                             checker=_provider(request, "integrity_checker"))
    audit(session, "recovery_finished", person.id, device.person_id, {"recovery": recovery_id, "device": device.id})
    session.commit()
    return device_out(device)
