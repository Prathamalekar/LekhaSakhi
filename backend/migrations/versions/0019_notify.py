"""notify: messages to a member's own phone (WhatsApp receipts and reminders, the balance call).

- notify_message: one row per kind, member and ref (a journal entry, a meeting's date, or the
  call's own id), so nothing is sent twice. It holds ids and a status, never the words.

Row-level security: a message belongs to its group.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLE = "notify_message"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("ref", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("provider_id", sa.String(), nullable=False),
        sa.Column("error", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("kind", "member_id", "ref", name="notify_message_once"))
    op.create_index(f"ix_{TABLE}_group_id", TABLE, ["group_id"])
    op.create_index(f"ix_{TABLE}_member_id", TABLE, ["member_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {TABLE} TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    op.execute(f'ALTER TABLE "{TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {TABLE}_in_scope ON "{TABLE}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table(TABLE)
