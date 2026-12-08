"""What registry does when a proposal is approved: post a verified cut-off sheet."""

from __future__ import annotations

from sqlmodel import Session

from ..approvals.models import Proposal
from ..approvals.proposals import executor, payload_of
from .cutoff_import import apply_cutoff


@executor("cutoff")
def _apply_cutoff(session: Session, p: Proposal) -> dict:
    data = payload_of(p)
    return apply_cutoff(session, data["sheet_id"], data["sheet_hash"], p.id)
