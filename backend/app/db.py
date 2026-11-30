"""Opens the SQLite file under DATA_DIR and creates the tables.

In Docker DATA_DIR is /data (the bolti-data volume). Running locally it
falls back to backend/data/, which .gitignore keeps out of git.
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import event as sa_event
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from . import models  # noqa: F401  (registers the tables on SQLModel.metadata)

DB_FILENAME = "bolti.db"

_APPEND_ONLY_TRIGGERS = (
    "CREATE TRIGGER IF NOT EXISTS event_no_update BEFORE UPDATE ON event "
    "BEGIN SELECT RAISE(ABORT, 'event history is append-only'); END",
    "CREATE TRIGGER IF NOT EXISTS event_no_delete BEFORE DELETE ON event "
    "BEGIN SELECT RAISE(ABORT, 'event history is append-only'); END",
)


def database_url(data_dir: str | os.PathLike[str] | None = None) -> str:
    default = Path(__file__).resolve().parent.parent / "data"
    directory = Path(data_dir or os.getenv("DATA_DIR") or default)
    directory.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{directory / DB_FILENAME}"


# Columns added after the first release: (table, column, ALTER statement). create_all() makes new
# tables but never changes existing ones, so older databases get these columns here.
_MIGRATIONS = (
    ("group", "opening_earnings", 'ALTER TABLE "group" ADD COLUMN opening_earnings INTEGER NOT NULL DEFAULT 0'),
)


def create_tables(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    with engine.begin() as conn:
        for table, column, statement in _MIGRATIONS:
            columns = {row[1] for row in conn.execute(text(f'PRAGMA table_info("{table}")'))}
            if column not in columns:
                conn.execute(text(statement))
        for statement in _APPEND_ONLY_TRIGGERS:
            conn.execute(text(statement))


def drop_tables(engine: Engine) -> None:
    SQLModel.metadata.drop_all(engine)


def make_engine(url: str | None = None) -> Engine:
    engine = create_engine(url or database_url(), connect_args={"check_same_thread": False})

    @sa_event.listens_for(engine, "connect")
    def _foreign_keys_on(dbapi_conn, _record):  # SQLite ignores foreign keys unless asked
        dbapi_conn.execute("PRAGMA foreign_keys = ON")

    create_tables(engine)
    return engine


def session(engine: Engine) -> Session:
    return Session(engine)
