"""Disputes her SHG could not settle, sent to the VO by her (trust.escalate_dispute).

The VO's office bearers read them through the federation session and advise in their own words.
The advice goes back to the SHG, which still settles the dispute in its own meeting, read aloud.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.phrases import Line, say
from ..core.time import now
from ..models import Group
from ..trust.disputes import WORDS, refresh
from ..trust.models import Dispute


@dataclass(frozen=True)
class Escalated:
    dispute: Dispute
    shg_name: str
    days_waiting: int


def escalated_to(session: Session, vo_id: str, day: date) -> list[Escalated]:
    """The disputes sent to this VO, waiting ones first, oldest first."""
    rows = session.exec(select(Dispute).where(Dispute.escalated_to == vo_id)
                        .order_by(Dispute.escalated_at)).all()   # type: ignore[arg-type]
    out = []
    for d in rows:
        refresh(session, d)
        shg = session.get(Group, d.group_id)
        out.append(Escalated(d, shg.name if shg else "", (day - d.escalated_at.date()).days if d.escalated_at else 0))
    return sorted(out, key=lambda e: (e.dispute.status != "open" or bool(e.dispute.vo_advice), -e.days_waiting))


def advise(session: Session, vo_id: str, dispute_id: str, said: str, *, by: str) -> tuple[Dispute, Line]:
    """The VO's advice, in its words, for the SHG's meeting to hear."""
    dispute = session.get(Dispute, dispute_id)
    if dispute is None or dispute.escalated_to != vo_id:
        raise api_error("unknown_dispute", "dispute_unknown", 404)
    words = " ".join(said.split())[:WORDS]
    if not words:
        fail("words_needed", "dispute_reason_needed", 422)
    dispute.vo_advice, dispute.advised_by, dispute.advised_at = words, by, now()
    session.add(dispute)
    session.flush()
    shg = session.get(Group, dispute.group_id)
    name = shg.name if shg else ""
    return dispute, say("dispute_vo_advised", shg=Line(name, name))
