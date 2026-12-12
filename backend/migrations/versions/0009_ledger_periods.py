"""ledger: closed periods and daily fingerprints.

- ledger_period: a closed month or financial year, with the books' head and the statements as
  they stood (`close_period`). Append-only: a closed period is never reopened or changed.
- daily_fingerprint: one Merkle root a day over every group's seals (`daily_fingerprint`). Only
  hashes, so it carries no group's data; append-only too.

Row-level security: a period belongs to its group. A fingerprint belongs to no group.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def upgrade() -> None:
    op.create_table(
        "ledger_period",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("start", sa.Date(), nullable=False),
        sa.Column("end", sa.Date(), nullable=False),
        sa.Column("last_entry_seq", sa.Integer(), nullable=False),
        sa.Column("last_entry_hash", sa.String(), nullable=False),
        sa.Column("statements", sa.String(), nullable=False),
        sa.Column("statements_hash", sa.String(), nullable=False),
        sa.Column("closing_entry_id", sa.String(ID), nullable=True),
        sa.Column("closed_by", sa.String(), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("group_id", "kind", "start", name="ledger_period_unique"),
        sa.CheckConstraint('start <= "end"', name="ledger_period_dates"))
    op.create_index("ix_ledger_period_group_id", "ledger_period", ["group_id"])

    op.create_table(
        "daily_fingerprint",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False, unique=True),
        sa.Column("root", sa.String(), nullable=False),
        sa.Column("seal_count", sa.Integer(), nullable=False),
        sa.Column("leaves", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))

    for table in ("ledger_period", "daily_fingerprint"):
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON ledger_period, daily_fingerprint TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    op.execute('ALTER TABLE "ledger_period" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "ledger_period" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY ledger_period_in_scope ON "ledger_period" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table("daily_fingerprint")
    op.drop_table("ledger_period")
