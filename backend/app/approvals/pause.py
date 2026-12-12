"""The emergency stop: one office bearer can pause the group's money, and two must resume it.

While paused, no money proposal can be made or executed; meeting turns (cash coming in) go on.
"""

from __future__ import annotations

from sqlmodel import Session

from ..core.errors import fail
from .models import Proposal
from .proposals import create_proposal, executor, is_paused


@executor("pause_money")
def _pause(session: Session, p: Proposal) -> dict:
    return {"paused": True}


@executor("resume_money")
def _resume(session: Session, p: Proposal) -> dict:
    return {"paused": False}


def pause_money(session: Session, group_id: str, *, requested_by: str, reason: str = "") -> Proposal:
    if is_paused(session, group_id):
        fail("already_paused", "money_paused", 409)
    return create_proposal(session, group_id, "pause_money", {"reason": " ".join(reason.split())},
                           requested_by=requested_by)


def resume_money(session: Session, group_id: str, *, requested_by: str) -> Proposal:
    if not is_paused(session, group_id):
        fail("not_paused", "money_not_paused", 409)
    return create_proposal(session, group_id, "resume_money", {}, requested_by=requested_by)
