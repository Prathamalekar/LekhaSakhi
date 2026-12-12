"""livelihoods: her plan to grow her income.

- livelihood_plan: steps drafted (by the model or the checked template for her kind of work), the
  amount she said it needs, the loan her bylaws allow and the schemes that protect the income; kept
  only after her "haan".

Row-level security: each row belongs to its group. Only she reads it (routes/access.py's OWN rule).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLE = "livelihood_plan"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False),
        sa.Column("activity_id", sa.String(ID), sa.ForeignKey("livelihood_activity.id"), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("wish", sa.String(), nullable=False),
        sa.Column("amount_needed", sa.Integer(), nullable=False),
        sa.Column("steps", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("loan_limit", sa.Integer(), nullable=True),
        sa.Column("schemes", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount_needed >= 0", name="livelihood_plan_amount"))
    rule = "app_scope_allows(group_id)"
    op.create_index(f"ix_{TABLE}_group_id", TABLE, ["group_id"])
    op.create_index(f"ix_{TABLE}_member_id", TABLE, ["member_id"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {TABLE} TO {APP_ROLE}")
    op.execute(f'ALTER TABLE "{TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(f'CREATE POLICY {TABLE}_in_scope ON "{TABLE}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table(TABLE)
