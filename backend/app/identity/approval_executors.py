"""What identity does when the office bearers approve a change of office bearers."""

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
