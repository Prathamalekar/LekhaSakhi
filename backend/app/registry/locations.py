"""Places from the Local Government Directory (LGD): state, district, block, gram panchayat, village.

The list is reference data, the same for every group, loaded from a CSV with the columns
`level,lgd_code,name,name_local,parent_code` (one row per place; a parent row comes before its
children). Build it from LGD's own downloads (lgdirectory.gov.in) and load it with
`python -m app.registry.locations <file.csv>`; loading again updates names and keeps codes.
The phone caches the list for offline search and refreshes it monthly (the `updated_at` field).
"""

from __future__ import annotations

import csv
import io
import sys
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, or_
from sqlmodel import Session, select

from ..core.errors import api_error
from ..core.time import now
from .models import Location

LEVELS = ("state", "district", "block", "gram_panchayat", "village")
PARENT_LEVEL = {"district": "state", "block": "district", "gram_panchayat": "block", "village": "gram_panchayat"}
# Where each kind of organisation sits (LokOS): an SHG in a village, a VO in a panchayat or
# village, a CLF in a block.
PLACE_OF = {"shg": ("village",), "vo": ("gram_panchayat", "village"), "clf": ("block",)}


@dataclass(frozen=True)
class Place:
    lgd_code: str
    level: str
    name: str
    name_local: str
    parent_code: str | None


def _place(row: Location) -> Place:
    return Place(row.lgd_code, row.level, row.name, row.name_local, row.parent_code)


def import_locations(session: Session, rows: Iterable[dict]) -> int:
    """Add or update places. Each parent must already exist (or come earlier in the rows)."""
    count = 0
    for raw in rows:
        level, code = (raw.get("level") or "").strip(), (raw.get("lgd_code") or "").strip()
        name, parent = (raw.get("name") or "").strip(), (raw.get("parent_code") or "").strip() or None
        if level not in LEVELS or not code.isdigit() or not name:
            raise ValueError(f"bad LGD row: {raw!r}")
        if level == "state":
            parent = None
        else:
            above = session.get(Location, parent) if parent else None
            if above is None or above.level != PARENT_LEVEL[level]:
                raise ValueError(f"LGD {code}: parent {parent!r} is not a {PARENT_LEVEL[level]}")
        row = session.get(Location, code) or Location(lgd_code=code, level=level, name=name)
        row.level, row.name, row.parent_code, row.updated_at = level, name, parent, now()
        row.name_local = (raw.get("name_local") or "").strip()
        session.add(row)
        session.flush()
        count += 1
    return count


def place(session: Session, lgd_code: str | None) -> Place | None:
    row = session.get(Location, lgd_code) if lgd_code else None
    return _place(row) if row else None


def chain(session: Session, lgd_code: str) -> list[Place]:
    """The place and everything above it, state first."""
    out: list[Place] = []
    code: str | None = lgd_code
    while code:
        row = session.get(Location, code)
        if row is None:
            break
        out.append(_place(row))
        code = row.parent_code
    return list(reversed(out))


def check_place(session: Session, lgd_code: str | None, kind: str) -> Place:
    """The organisation's place, which must be a known LGD code at the right level."""
    found = place(session, lgd_code)
    if found is None or found.level not in PLACE_OF[kind]:
        raise api_error("place_unknown", "place_unknown", 422)
    return found


def find_location(session: Session, text: str = "", *, codes: list[str] | None = None, level: str | None = None,
                  parent_code: str | None = None, limit: int = 50) -> list[Place]:
    """Search places by name (English or local script), by codes, by level or under a parent."""
    query = select(Location)
    if codes:
        query = query.where(Location.lgd_code.in_(codes))  # type: ignore[attr-defined]
    if level:
        query = query.where(Location.level == level)
    if parent_code:
        query = query.where(Location.parent_code == parent_code)
    words = " ".join(text.split())
    if words:
        like = f"%{words.lower()}%"
        query = query.where(or_(func.lower(Location.name).like(like), Location.name_local.like(f"%{words}%")))  # type: ignore[attr-defined]
    rows = session.exec(query.order_by(Location.level, Location.name).limit(max(1, min(limit, 500)))).all()
    return [_place(r) for r in rows]


def main(argv: list[str]) -> int:
    """Load an LGD CSV, read from standard input, into the database named by DATABASE_URL (or OpenBao):

        python -m app.registry.locations < places.csv
    """
    from ..core.database import SYSTEM, make_engine, scoped_session
    from ..core.settings import get_settings

    if argv or sys.stdin.isatty():
        print("usage: python -m app.registry.locations < places.csv", file=sys.stderr)
        return 2
    rows = csv.DictReader(io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", newline=""))
    engine = make_engine(get_settings().database_url)
    with scoped_session(engine, SYSTEM) as session:
        count = import_locations(session, rows)
        session.commit()
    print(f"{count} places loaded")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
