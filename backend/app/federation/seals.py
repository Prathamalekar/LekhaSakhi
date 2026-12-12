"""The VO's seal inbox (`receive_seal`): each SHG's recent meeting seals, with its books checked.

A seal is stored by the SHG when its office bearers sign it (meetings.seal); the VO does not keep
a copy, it reads the SHG's under row-level security and re-checks the whole chain with
trust.verify.check_books: every entry, every seal following the one before, every signature.
Only a seal's totals leave here: how many came, what was collected and counted, never who paid what.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlmodel import Session, select

from ..ledger.models import Seal
from ..models import Group
from ..trust.verify import check_books

INBOX_DAYS = 60


@dataclass
class SealRow:
    seal_id: str
    number: int
    meeting_on: date | None
    sealed_on: date
    present: int
    collected: int
    cash_expected: int
    counted_cash: int


@dataclass
class ShgSeals:
    group_id: str
    name: str
    books_ok: bool
    problem: str | None
    seals: list[SealRow] = field(default_factory=list)


def _row(seal: Seal) -> SealRow:
    payload = json.loads(seal.payload)
    meeting_on = payload.get("date")
    return SealRow(seal.id, int(payload.get("number", seal.seq)),
                   date.fromisoformat(meeting_on) if meeting_on else None, seal.created_at.date(),
                   len(payload.get("present", [])), int(payload.get("collected", 0)),
                   int(payload.get("cash_expected", 0)), int(payload.get("counted_cash", 0)))


def seal_inbox(session: Session, vo: Group, day: date, rp_id: str) -> list[ShgSeals]:
    """Each SHG under the VO: its seals of the last INBOX_DAYS days, and whether its books hold."""
    since = day - timedelta(days=INBOX_DAYS)
    out = []
    for shg in session.exec(select(Group).where(Group.parent_id == vo.id, Group.kind == "shg")
                            .order_by(Group.name, Group.id)).all():
        check = check_books(session, shg.id, rp_id)
        seals = session.exec(select(Seal).where(Seal.group_id == shg.id)
                             .order_by(Seal.seq.desc())).all()  # type: ignore[attr-defined]
        out.append(ShgSeals(shg.id, shg.name, check.ok, check.problem,
                            [_row(s) for s in seals if s.created_at.date() >= since]))
    return out
