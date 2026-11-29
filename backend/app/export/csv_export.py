"""The LokOS-style CSV for one meeting: one row per member.

Called "LokOS-style", not "LokOS format": LokOS's import format is not confirmed.
"""

from __future__ import annotations

import csv
import io
from typing import Iterable

from ..ledger.engine import CONFIRMED, FINE, INTEREST, PRINCIPAL, SAVINGS, Entry, type_totals

COLUMNS = ["date", "group", "member", "savings", "interest", "principal", "fine", "status"]


def meeting_csv(meeting_date: str, group_name: str,
                members: Iterable[tuple[int, str, str]], entries: list[Entry]) -> str:
    """members: (id, name, status) tuples. Only confirmed rows are counted."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for member_id, name, status in members:
        totals = type_totals((e for e in entries if e.member_id == member_id), status=CONFIRMED)
        writer.writerow([meeting_date, group_name, name, totals[SAVINGS], totals[INTEREST],
                         totals[PRINCIPAL], totals[FINE], status])
    return out.getvalue()
