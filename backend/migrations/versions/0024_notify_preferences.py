"""notify: her choices for messages (channel, language, the hour) and voice notes.

- notify_preference: versions of her choices; a draft read back to her, kept after her "haan".
- notify_message.media_hash: a voice note's audio is fetched by Twilio with a one-off token; only
  its SHA-256 is kept.

Row-level security: each preference row belongs to its group, like notify_message.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLE = "notify_preference"


def upgrade() -> None:
    op.add_column("notify_message", sa.Column("media_hash", sa.String(), nullable=False, server_default=""))
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False),
        sa.Column("channel", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("remind_hour", sa.Integer(), nullable=False),
        sa.Column("said", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("remind_hour BETWEEN 0 AND 23", name="notify_preference_hour"))
    rule = "app_scope_allows(group_id)"
    op.create_index(f"ix_{TABLE}_group_id", TABLE, ["group_id"])
    op.create_index(f"ix_{TABLE}_member_id", TABLE, ["member_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {TABLE} TO {APP_ROLE}")
    op.execute(f'ALTER TABLE "{TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {TABLE}_in_scope ON "{TABLE}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table(TABLE)
    op.drop_column("notify_message", "media_hash")
