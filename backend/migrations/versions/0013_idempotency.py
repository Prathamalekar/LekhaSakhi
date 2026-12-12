"""Safe retries: idempotent_request keeps each write sent with an Idempotency-Key, and its
answer, for 24 hours (core.idempotency), so a phone's retry never posts twice.

Row-level security: only the system scope reads or writes it; no person's request sees a row.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
TABLE = "idempotent_request"
SYSTEM_ONLY = "coalesce(current_setting('app.group_ids', true), '') = '*'"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("person_id", sa.String(), nullable=False),
        sa.Column("key", sa.String(100), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("request_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_type", sa.String(), nullable=False),
        sa.Column("response_body", sa.LargeBinary(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("person_id", "key", name="idempotent_request_once"))
    op.create_index("ix_idempotent_request_expires_at", TABLE, ["expires_at"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON {TABLE} TO {APP_ROLE}")
    op.execute(f'ALTER TABLE "{TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {TABLE}_system_only ON "{TABLE}" USING ({SYSTEM_ONLY}) WITH CHECK ({SYSTEM_ONLY})')


def downgrade() -> None:
    op.drop_table(TABLE)
