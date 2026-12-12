"""Office bearers, the CRP and their passkeys (app.identity). Signing itself is under /proposals."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.phrases import say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..identity.models import PersonRecord
from ..identity.passkeys import begin_passkey_registration, finish_passkey_registration
from ..registry.office_bearers import set_office_bearers as set_office_bearers_in_registry
from ..identity.roles import (OFFICE_BEARER_ROLES, SIGNING_ORDER, office_bearers,
                              office_bearers_locked, require, signing_role)
from ..identity.schemas import OfficeBearerOut, OfficeBearersIn, OfficeBearersOut, PasskeyIn
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, the_group

router = APIRouter()


def _out(session: Session, group_id: str) -> OfficeBearersOut:
    obs = office_bearers(session, group_id)
    return OfficeBearersOut(locked=any(ob.has_passkey for ob in obs),
                            office_bearers=[OfficeBearerOut(**ob.__dict__) for ob in obs])


@router.get("/office-bearers", response_model=OfficeBearersOut)
def list_office_bearers(session: Session = Depends(get_session)) -> OfficeBearersOut:
    return _out(session, the_group(session).id)


@router.put("/office-bearers", response_model=OfficeBearersOut)
def set_office_bearers(body: OfficeBearersIn, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> OfficeBearersOut:
    """The first appointment. Once an office bearer has a passkey, a change needs their approval."""
    group = the_group(session)
    require(session, person, "manage_people", group.id)
    if office_bearers_locked(session, group.id):
        fail("office_bearers_locked", "office_bearers_locked", 409)
    set_office_bearers_in_registry(session, group.id, {r: getattr(body, r) for r in OFFICE_BEARER_ROLES},
                                   resolution=body.resolution, requested_by=person.id)
    audit(session, "office_bearers_appointed", person.id, group.id,
          {"members": {r: getattr(body, r) for r in OFFICE_BEARER_ROLES}})
    session.commit()
    return _out(session, group.id)


def _signer(session: Session, person: Person, person_id: str) -> PersonRecord:
    """Someone who signs (an office bearer or the CRP) in a group, an SHG or a VO or CLF, where the
    one asking may manage people. Never from a shared group phone."""
    from sqlmodel import select

    from ..identity.models import Role
    from ..identity.roles import can

    if person.device_kind == "group_phone":
        fail("passkey_not_on_shared_phone", "passkey_not_on_shared_phone", 403)
    if not person.admin and not any(can(session, person, "manage_people", g) for g in person.group_ids):
        fail("not_allowed", "not_allowed", 403)
    record = session.get(PersonRecord, person_id)
    held = select(Role.group_id).where(Role.person_id == person_id, Role.ended_at.is_(None))  # type: ignore[union-attr]
    groups = sorted(set(session.exec(held).all()))
    signs_in = [g for g in groups if signing_role(session, person_id, g, SIGNING_ORDER) is not None]
    if record is None or not signs_in:
        raise api_error("unknown_person", "person_unknown", 404)
    if not any(can(session, person, "manage_people", g) for g in signs_in):
        fail("not_allowed", "not_allowed", 403)
    return record


@router.post("/people/{person_id}/passkeys/options")
def passkey_options(person_id: str, session: Session = Depends(get_session),
                    settings: Settings = Depends(get_settings),
                    person: Person = Depends(current_person)) -> dict[str, Any]:
    """WebAuthn creation options: she touches her fingerprint on her own phone."""
    _signer(session, person, person_id)
    options = begin_passkey_registration(session, person_id, settings)
    session.commit()
    return options


@router.post("/people/{person_id}/passkeys", response_model=PhraseOut)
def add_passkey(person_id: str, body: PasskeyIn, session: Session = Depends(get_session),
                settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> PhraseOut:
    record = _signer(session, person, person_id)
    key = finish_passkey_registration(session, person_id, body.credential, settings, body.device_label)
    audit(session, "passkey_added", person.id, person_id, {"passkey": key.id})
    session.commit()
    return phrase(say("passkey_added", name=(record.name, record.name)))
