"""The server referee: a mark on a synced turn whose words the server read differently.

- turn: recheck (amounts_differ | not_understood), recheck_heard (JSON: what the server read),
  and who cleared the mark, when, and what they found.

The turn table's own row-level security already covers these columns.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

COLUMNS = (("recheck", sa.String()), ("recheck_heard", sa.String()), ("recheck_cleared_by", sa.String()),
           ("recheck_cleared_at", sa.DateTime(timezone=True)), ("recheck_note", sa.String()))


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("turn", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("turn", name)
