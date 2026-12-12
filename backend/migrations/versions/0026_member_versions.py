"""registry: her profile's versions and history, and conflicts between two edits (`resolve_conflict`).

- member.version: each change adds one.
- member_change: which fields went from what to what, by whom (an encrypted ID only noted).
- profile_conflict: two edits to the same field, held for a person to choose.

Row-level security: each row belongs to its group.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def _scoped(table: str) -> None:
    rule = "app_scope_allows(group_id)"
    op.create_index(f"ix_{table}_group_id", table, ["group_id"])
    op.create_index(f"ix_{table}_member_id", table, ["member_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {table} TO {APP_ROLE}")
    op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def upgrade() -> None:
    op.add_column("member", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.create_table(
        "member_change",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("fields", sa.String(), nullable=False),
        sa.Column("changed_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("member_id", "version", name="member_change_once"))
    _scoped("member_change")
    op.create_table(
        "profile_conflict",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False),
        sa.Column("base_version", sa.Integer(), nullable=False),
        sa.Column("fields", sa.String(), nullable=False),
        sa.Column("proposed_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("resolved_by", sa.String(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True))
    _scoped("profile_conflict")


def downgrade() -> None:
    op.drop_table("profile_conflict")
    op.drop_table("member_change")
    op.drop_column("member", "version")
