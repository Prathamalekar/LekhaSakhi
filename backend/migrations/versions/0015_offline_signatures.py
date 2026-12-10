"""Signatures made offline (S3): what an offline signature signed, and its nonce, used once.

- signature: subject_event_id, subject_hash, nonce and issued_at, kept for a signature made
  offline, so "Hisaab jaanchiye" can recompute its challenge and check it again.
- offline_nonce: each nonce an offline signature used, once per group.

Row-level security: every nonce belongs to its group.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
OFFLINE_COLUMNS = (("subject_event_id", sa.String(ID)), ("subject_hash", sa.String()), ("nonce", sa.String()),
                   ("issued_at", sa.String()))


def upgrade() -> None:
    for name, kind in OFFLINE_COLUMNS:
        op.add_column("signature", sa.Column(name, kind, nullable=True))
    op.create_table(
        "offline_nonce",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("nonce", sa.String(40), nullable=False),
        sa.Column("person_id", sa.String(ID), nullable=False),
        sa.Column("proposal_id", sa.String(ID), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("group_id", "nonce", name="offline_nonce_once"))
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON offline_nonce TO {APP_ROLE}")
    op.execute('ALTER TABLE "offline_nonce" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "offline_nonce" FORCE ROW LEVEL SECURITY')
    rule = "app_scope_allows(group_id)"
    op.execute(f'CREATE POLICY offline_nonce_in_scope ON "offline_nonce" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table("offline_nonce")
    for name, _ in reversed(OFFLINE_COLUMNS):
        op.drop_column("signature", name)
