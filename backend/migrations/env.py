"""Runs the migrations. The app calls this through app.core.database.migrate on every start."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool, text
from sqlmodel import SQLModel

from app import models  # noqa: F401  (registers today's tables on SQLModel.metadata)
from app.core import audit  # noqa: F401  (registers audit_log)

config = context.config
target_metadata = SQLModel.metadata
MIGRATION_LOCK = 72_616_011   # any fixed number: one pg_advisory_xact_lock key for migrations


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from app.core.database import database_or_fail
    from app.core.settings import get_settings
    return database_or_fail(get_settings().database_url)


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True,
                      dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, transaction_per_migration=False,
                          compare_type=True)   # `alembic check` also compares column types
        with context.begin_transaction():
            # Two app processes starting together must not both migrate.
            connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MIGRATION_LOCK})
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
