"""Designations and signatories: who is the group's president, secretary and treasurer.

The first appointment is recorded directly. Once any office bearer has a passkey the posts are
locked: a change becomes a proposal (approvals kind "office_bearers") that they must approve,
with the group's spoken resolution. Either way the roles themselves live in `identity`.
All three office bearers are the group's signatories.
"""

from __future__ import annotations

from sqlmodel import Session

from ..approvals.models import Proposal
from ..core.errors import fail
from ..identity.roles import OFFICE_BEARER_ROLES, OfficeBearer, appoint_office_bearers, office_bearers_locked


def set_office_bearers(session: Session, group_id: str, assignments: dict[str, str], *, resolution: str,
                       requested_by: str) -> list[OfficeBearer] | Proposal:
    """Appoint them (before any passkey), or ask the current office bearers to approve the change."""
    from ..approvals.proposals import create_proposal

    if set(assignments) != set(OFFICE_BEARER_ROLES):
        fail("three_posts", "office_bearers_three", 422)
    clean = " ".join(resolution.split())[:500]
    if not office_bearers_locked(session, group_id):
        return appoint_office_bearers(session, group_id, assignments, granted_by=requested_by, resolution=clean)
    if not clean:
        fail("resolution_required", "office_bearers_resolution_required", 422)
    return create_proposal(session, group_id, "office_bearers", {**assignments, "resolution": clean},
                           requested_by=requested_by)
