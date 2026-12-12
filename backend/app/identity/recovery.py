"""Replacing a lost phone.

1. `begin_recovery`: someone who manages people opens a case for her, with a spoken reason. It
   becomes a proposal (kind "recovery") that two office bearers and the CRP must sign. She
   cannot sign her own case.
2. `approve_recovery`: runs when that proposal is approved. Every old key of hers is revoked at
   once: passkeys, phones and sign-ins. A thief holding the old phone can do nothing more.
3. `finish_recovery`: her new phone is bound. She then adds a fresh passkey on it.
"""

from __future__ import annotations

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.ids import new_id
from ..core.time import now
from .devices import IntegrityChecker, bind_device, live_devices, revoke_device
from .models import Device, Passkey, Recovery, Role
from .sessions import revoke_sessions


def get_recovery(session: Session, recovery_id: str) -> Recovery:
    case = session.get(Recovery, recovery_id)
    if case is None:
        raise api_error("unknown_recovery", "recovery_unknown", 404)
    return case


def open_case(session: Session, person_id: str) -> Recovery | None:
    """Her unfinished case whose proposal can still go ahead, if any."""
    from ..approvals.models import OPEN_STATUSES, Proposal
    from ..approvals.proposals import refresh

    for case in session.exec(select(Recovery).where(Recovery.person_id == person_id,
                                                    Recovery.finished_at.is_(None))).all():  # type: ignore[union-attr]
        p = session.get(Proposal, case.proposal_id)
        if case.approved_at is not None or (p is not None and refresh(session, p).status in OPEN_STATUSES):
            return case
    return None


def begin_recovery(session: Session, group_id: str, person_id: str, reason: str, *, requested_by: str) -> Recovery:
    """Open a case to replace her lost phone, waiting for two office bearers and the CRP."""
    from ..approvals.proposals import create_proposal

    if session.exec(select(Role).where(Role.person_id == person_id, Role.group_id == group_id,
                                       Role.ended_at.is_(None))).first() is None:  # type: ignore[union-attr]
        fail("unknown_person", "person_unknown", 404)
    clean = " ".join(reason.split())[:300]
    if not clean:
        fail("reason_required", "recovery_reason_required", 422)
    if open_case(session, person_id) is not None:
        fail("recovery_open", "recovery_open", 409)
    case_id = new_id()
    p = create_proposal(session, group_id, "recovery",
                        {"recovery_id": case_id, "person_id": person_id, "reason": clean},
                        requested_by=requested_by)
    case = Recovery(id=case_id, group_id=group_id, person_id=person_id, proposal_id=p.id, reason=clean,
                    requested_by=requested_by)
    session.add(case)
    session.flush()
    return case


def approve_recovery(session: Session, recovery_id: str, *, approved_by: str) -> Recovery:
    """The approved case: revoke every passkey, phone and sign-in she had."""
    case = get_recovery(session, recovery_id)
    if case.approved_at is not None:
        return case
    at = now()
    for key in session.exec(select(Passkey).where(Passkey.person_id == case.person_id,
                                                  Passkey.revoked_at.is_(None))).all():  # type: ignore[union-attr]
        key.revoked_at = at
        session.add(key)
    for device in live_devices(session, case.person_id):
        revoke_device(session, device, revoked_by=approved_by)
    revoke_sessions(session, person_id=case.person_id)
    case.approved_at = at
    session.add(case)
    session.flush()
    return case


def finish_recovery(session: Session, recovery_id: str, public_key: str, app_version: str, *, finished_by: str,
                    label: str = "", integrity_token: str | None = None,
                    checker: IntegrityChecker | None = None) -> Device:
    """Bind her new phone once the case is approved. A case finishes once."""
    case = get_recovery(session, recovery_id)
    if case.approved_at is None:
        fail("recovery_not_approved", "recovery_not_approved", 409)
    if case.finished_at is not None:
        fail("recovery_finished", "recovery_finished", 409)
    device = bind_device(session, case.person_id, public_key, app_version, bound_by=finished_by, label=label,
                         integrity_token=integrity_token, checker=checker)
    case.finished_at, case.new_device_id = now(), device.id
    session.add(case)
    session.flush()
    return device
