"""Enrolment codes (S4): a single-use code that binds a new phone before anyone can sign in on it.

- enrolment: the code's hash (never the code), whose phone and which kind, its 15 minutes, the
  wrong tries counted against it, and the phone it bound.

Row-level security: a code belongs to its group. One made by the server's operator for the
first person has no group, so only the system scope ("*") sees it; redeeming runs as the system.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def upgrade() -> None:
    op.create_table(
        "enrolment",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("person_id", sa.String(ID), sa.ForeignKey("person.id"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=True),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tries", sa.Integer(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("device_id", sa.String(ID), sa.ForeignKey("device.id"), nullable=True))
    op.create_index("ix_enrolment_code_hash", "enrolment", ["code_hash"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON enrolment TO {APP_ROLE}")
    op.execute('ALTER TABLE "enrolment" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "enrolment" FORCE ROW LEVEL SECURITY')
    rule = "app_scope_allows(group_id)"
    op.execute(f'CREATE POLICY enrolment_in_scope ON "enrolment" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table("enrolment")
