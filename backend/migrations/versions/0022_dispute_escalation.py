"""trust and federation: a dispute she sends to her VO, and the VO's advice.

- dispute.escalated_to / escalated_at / escalation_said: the VO, when, and why in her words.
- dispute.vo_advice / advised_by / advised_at: what the VO's office bearers advise. The group still
  settles it in its own meeting.

Row-level security is unchanged: a dispute belongs to its SHG, and the VO reads it through its
federation session (the VO and the groups under it).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

ID = 26
COLUMNS = ("escalated_to", "escalated_at", "escalation_said", "vo_advice", "advised_by", "advised_at")


def upgrade() -> None:
    op.add_column("dispute", sa.Column("escalated_to", sa.String(ID), nullable=True))
    op.add_column("dispute", sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dispute", sa.Column("escalation_said", sa.String(), nullable=False, server_default=""))
    op.add_column("dispute", sa.Column("vo_advice", sa.String(), nullable=False, server_default=""))
    op.add_column("dispute", sa.Column("advised_by", sa.String(), nullable=True))
    op.add_column("dispute", sa.Column("advised_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_dispute_escalated_to", "dispute", ["escalated_to"])


def downgrade() -> None:
    op.drop_index("ix_dispute_escalated_to", table_name="dispute")
    for column in reversed(COLUMNS):
        op.drop_column("dispute", column)
