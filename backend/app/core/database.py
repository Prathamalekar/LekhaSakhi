"""PostgreSQL: the engine, migrations, and sessions limited to one person's groups.

Replaces the old SQLite db.py. The tables are made only by Alembic migrations
(backend/migrations); the app runs them on start, so `docker compose up` still works alone.

Row-level security: the migration creates the role `lekhasakhi_app` and policies that let it
see only rows of the groups named in the setting `app.group_ids` (a comma-separated list of
group ids, or "*" for every group). Every transaction a scoped session begins first runs
`SET LOCAL ROLE lekhasakhi_app` and sets `app.group_ids`, both local to that transaction, so
nothing leaks into the next request that reuses the connection. With no scope set, the
policies show nothing: a forgotten scope fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from alembic import command
from alembic.config import Config
from sqlalchemy import event, text
from sqlalchemy.engine import Connection, Engine
from sqlmodel import Session, create_engine

if TYPE_CHECKING:
    from ..identity import Person

APP_ROLE = "lekhasakhi_app"
SCOPE_SETTING = "app.group_ids"
ALL_GROUPS = "*"
BACKEND_DIR = Path(__file__).resolve().parents[2]
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"
MIGRATIONS_DIR = BACKEND_DIR / "migrations"


NO_DATABASE = ("DATABASE_URL is not set. Docker Compose sets it; outside Docker, start the dev database "
               "and set DATABASE_URL=postgresql+psycopg://lekhasakhi@localhost:5433/lekhasakhi")


def database_or_fail(url: str) -> str:
    if not url:
        raise RuntimeError(NO_DATABASE)
    return url


def make_engine(url: str) -> Engine:
    return create_engine(database_or_fail(url), pool_pre_ping=True)


def alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI)) if ALEMBIC_INI.is_file() else Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return config


def migrate(url: str, revision: str = "head") -> None:
    """Bring the database up to `revision` (the newest by default). Safe to run on every start."""
    command.upgrade(alembic_config(database_or_fail(url)), revision)


@dataclass(frozen=True)
class Scope:
    """The groups a request may see: some group ids, or every group."""
    group_ids: tuple[str, ...] = ()
    all_groups: bool = False

    def setting(self) -> str:
        return ALL_GROUPS if self.all_groups else ",".join(self.group_ids)


SYSTEM = Scope(all_groups=True)   # start-up seeding and the demo reset


def scope_for(person: "Person") -> Scope:
    """The groups this person may see. The development user sees every group."""
    if person.all_groups:
        return SYSTEM
    return Scope(group_ids=tuple(person.group_ids))


def apply_scope(connection: Connection, scope: Scope) -> None:
    """Run the rest of this transaction as the app role, limited to the scope's groups."""
    # APP_ROLE is a constant, never user input.
    connection.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))  # nosemgrep: python.sqlalchemy.security.audit.avoid-sqlalchemy-text.avoid-sqlalchemy-text
    connection.execute(text("SELECT set_config(:name, :value, true)"),
                       {"name": SCOPE_SETTING, "value": scope.setting()})


def scoped_session(engine: Engine, scope: Scope) -> Session:
    """A session whose every transaction is limited to the scope (see the module notes)."""
    session = Session(engine)

    @event.listens_for(session, "after_begin")
    def _limit(_session, _transaction, connection: Connection) -> None:
        apply_scope(connection, scope)

    return session
