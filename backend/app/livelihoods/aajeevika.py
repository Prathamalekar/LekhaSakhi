"""`aajeevika_export`: her income record as rows for the Digital Aajeevika Register, which LokOS keeps.

Only with her consent to share with LokOS (`share_with_lokos`). One row per activity and month,
from the entries she kept after her "haan". Called "Aajeevika-style": the Register's own import
format is confirmed with the state before any upload, and nothing here uploads.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session

from ..identity.consent import require_consent
from ..models import Member
from .diary import activities_of, entries_of
from .models import IN

PURPOSE = "share_with_lokos"
COLUMNS = ["member_code", "month", "activity_type", "activity_name", "income", "costs", "net"]
UNCODED = ""                     # no LokOS member code yet: the CRP fills it in LokOS


@dataclass(frozen=True)
class Row:
    month: str                   # YYYY-MM
    kind: str
    name: str
    income: int
    costs: int

    @property
    def net(self) -> int:
        return self.income - self.costs


def aajeevika_rows(session: Session, member: Member, start: date, end: date) -> list[Row]:
    """`aajeevika_export`: her kept diary, by month and activity. Refused without her consent."""
    require_consent(session, member.id, PURPOSE)
    activities = {a.id: a for a in activities_of(session, member.group_id, member.id)}
    totals: dict[tuple[str, str], list[int]] = {}
    for e in entries_of(session, member.group_id, member.id, start, end):
        slot = totals.setdefault((e.day.strftime("%Y-%m"), e.activity_id or ""), [0, 0])
        slot[0 if e.direction == IN else 1] += e.amount
    rows = []
    for (month, activity_id), (income, costs) in sorted(totals.items()):
        activity = activities.get(activity_id)
        kind, name = (activity.kind, activity.name) if activity else ("other", "")
        rows.append(Row(month, kind, name, income, costs))
    return rows


def _cell(value: str) -> str:
    """Her own words go into a spreadsheet: never let them start a formula."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def aajeevika_csv(member: Member, rows: list[Row]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for r in rows:
        writer.writerow([member.lokos_code or UNCODED, r.month, r.kind, _cell(r.name), r.income, r.costs, r.net])
    return out.getvalue()
