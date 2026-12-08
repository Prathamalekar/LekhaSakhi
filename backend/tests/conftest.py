"""PostgreSQL for the tests.

Tests that need a database ask for `fresh_db` (an empty, migrated database's URL) or
`owner_engine` (a connection as the database owner, which row-level security does not limit).
Pure tests (numbers, amounts, ledger maths) need neither and run without PostgreSQL.

The database is TEST_DATABASE_URL, by default the `lekhasakhi_test` database on the dev server:
    docker compose --profile dev up -d dev-db
It is wiped and migrated from scratch once per test run, and emptied before each test.
"""

from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.core.database import migrate

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+psycopg://lekhasakhi:lekhasakhi@localhost:5433/lekhasakhi_test")
TABLES = ("audit_log", "action", "meeting_notes", "utterance", "event", "transaction", "attendance",
          "meeting", "member", "group")


def _create_database(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            if not conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"),
                                {"name": target.database}).scalar():
                conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    finally:
        admin.dispose()


def _wipe_schema(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


@pytest.fixture(scope="session")
def database_url() -> str:
    try:
        _create_database(TEST_DATABASE_URL)
    except OperationalError as exc:
        pytest.fail(f"PostgreSQL is not reachable at {make_url(TEST_DATABASE_URL).render_as_string()}"
                    f" ({type(exc).__name__}). Start it with: docker compose --profile dev up -d dev-db",
                    pytrace=False)
    engine = create_engine(TEST_DATABASE_URL)
    _wipe_schema(engine)
    engine.dispose()
    migrate(TEST_DATABASE_URL)
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def owner_engine(database_url: str):
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def fresh_db(database_url: str, owner_engine: Engine) -> str:
    """An empty, migrated database for one test. Returns its URL."""
    with owner_engine.begin() as conn:
        conn.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in TABLES)))
    return database_url
