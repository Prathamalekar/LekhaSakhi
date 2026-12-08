"""What identity does when a proposal is approved: change office bearers, retire a phone, or
revoke a lost phone's keys for recovery."""

from __future__ import annotations

from sqlmodel import Session

from ..approvals.models import Proposal
from ..approvals.proposals import executor, payload_of
from .roles import OFFICE_BEARER_ROLES, appoint_office_bearers


@executor("office_bearers")
def _change_office_bearers(session: Session, p: Proposal) -> dict:
    data = payload_of(p)
    obs = appoint_office_bearers(session, p.group_id, {r: data[r] for r in OFFICE_BEARER_ROLES},
                                 granted_by=f"proposal:{p.id}", resolution=data.get("resolution", ""))
    return {ob.role: ob.person_id for ob in obs}


@executor("revoke_device")
def _revoke_device(session: Session, p: Proposal) -> dict:
    from .devices import get_device, revoke_device

    device = get_device(session, payload_of(p)["device_id"])
    revoke_device(session, device, revoked_by=f"proposal:{p.id}")
    return {"device_id": device.id, "revoked": True}


@executor("recovery")
def _approve_recovery(session: Session, p: Proposal) -> dict:
    from .recovery import approve_recovery

    case = approve_recovery(session, payload_of(p)["recovery_id"], approved_by=f"proposal:{p.id}")
    return {"recovery_id": case.id, "person_id": case.person_id, "old_keys_revoked": True}
