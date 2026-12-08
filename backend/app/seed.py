"""Loads and resets the demo group from backend/seed/jai_maa_durga_shg.json."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from .core.database import SYSTEM, scoped_session
from .models import Group, Member

# backend/seed locally; /app/seed in the Docker image (the Dockerfile copies it there).
# Every table the demo reset empties. audit_log is not one of them: the audit survives a reset.
APP_TABLES = ("group", "member", "meeting", "attendance", "transaction", "event", "utterance",
              "meeting_notes", "action", "person", "role", "passkey", "challenge")
SEED_FILE = Path(__file__).resolve().parent.parent / "seed" / "jai_maa_durga_shg.json"


def load_seed_data(path: Path = SEED_FILE) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def _insert(session: Session, data: dict) -> None:
    group = Group(**data["group"])
    session.add(group)
    session.flush()
    for m in data["members"]:
        session.add(Member(group_id=group.id, name_roman=m["name_roman"],
                           name_devanagari=m["name_devanagari"],
                           aliases=json.dumps(m.get("aliases", []), ensure_ascii=False),
                           savings_total=m["savings_total"], loan_principal=m["loan_principal"]))


def seed_if_empty(engine: Engine, path: Path = SEED_FILE) -> bool:
    """Load the demo group on first start. Returns True if it loaded anything."""
    with scoped_session(engine, SYSTEM) as session:
        if session.exec(select(Group)).first() is not None:
            return False
        _insert(session, load_seed_data(path))
        session.commit()
    return True


def reset_demo(engine: Engine, path: Path = SEED_FILE, with_demo: bool = True) -> None:
    """Empty every table (history included); reload the demo group, or leave the app empty.

    TRUNCATE skips the append-only triggers, as dropping the tables did before; it is the demo
    reset's alone, and becomes practice mode (never in production) in a later stage.
    """
    with scoped_session(engine, SYSTEM) as session:
        tables = ", ".join(f'"{t}"' for t in APP_TABLES)           # constant table names, never user input
        session.execute(text(f"TRUNCATE {tables}"))  # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
        if with_demo:
            _insert(session, load_seed_data(path))
        session.commit()
