"""`refresh_rates`: small savings rates by quarter, from one dated file (planner/rates.yaml).

The government sets these rates each quarter, so a rate is shown only for the quarter it was notified
for, and only after a person checked it against the notification. Outside its quarter, or unchecked,
there is no rate: the app says the government sets it each quarter and to ask at the bank or post
office, rather than repeat an old number. Adding a quarter is an edit to the file; no code changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

RATES_FILE = Path(__file__).with_name("rates.yaml")


@dataclass(frozen=True)
class Quarter:
    start: date
    end: date
    source: str
    checked_by: str
    tenths: dict[str, int]


def _quarter(raw: dict[str, Any]) -> Quarter:
    start, end = raw["from"], raw["to"]
    tenths = {str(k): int(v) for k, v in (raw.get("tenths") or {}).items()}
    if not isinstance(start, date) or not isinstance(end, date) or end < start:
        raise ValueError("rates.yaml: a quarter needs from <= to, as dates")
    if any(v <= 0 or v > 200 for v in tenths.values()):
        raise ValueError("rates.yaml: a rate is tenths of a percent, between 1 and 200")
    return Quarter(start, end, str(raw.get("source") or ""), str(raw.get("checked_by") or ""), tenths)


@lru_cache(maxsize=1)
def quarters(path: Path = RATES_FILE) -> tuple[Quarter, ...]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return tuple(_quarter(q) for q in data.get("quarters") or [])


def rate_for(scheme_id: str, day: date, *, known: tuple[Quarter, ...] | None = None) -> dict[str, Any] | None:
    """The checked rate for this scheme on this day, or None (not this quarter's, or not checked)."""
    for q in known if known is not None else quarters():
        if q.start <= day <= q.end and q.checked_by.strip() and scheme_id in q.tenths:
            return {"tenths": q.tenths[scheme_id], "from_date": q.start.isoformat(), "to_date": q.end.isoformat(),
                    "source": q.source}
    return None
