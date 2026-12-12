"""federation: one-time codes that link an SHG to its VO (or a VO to its CLF) from the app.

- federation_link_code: made by the VO's people (only the hash is stored), redeemed once by the SHG's
  people manager after her "haan", within 48 hours; wrong codes count tries against every open code.

Row-level security: each row belongs to its VO (group_id). Redeeming reads it with the system scope
after the SHG side's own access rule passed (federation.linking).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLE = "federation_link_code"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("code_hash", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_by_group", sa.String(ID), nullable=True))
    rule = "app_scope_allows(group_id)"
    op.create_index(f"ix_{TABLE}_group_id", TABLE, ["group_id"])
    op.create_index(f"ix_{TABLE}_code_hash", TABLE, ["code_hash"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {TABLE} TO {APP_ROLE}")
    op.execute(f'ALTER TABLE "{TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {TABLE}_in_scope ON "{TABLE}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table(TABLE)
