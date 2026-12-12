"""planner and livelihoods: her goals, the schemes she joins, her activities and her income diary.

- planner_goal: a savings goal, drafted from her words and kept after her "haan"; a change is a new
  version that `replaces` the old one.
- planner_enrolment: a scheme she is joining or joined.
- livelihood_activity, livelihood_entry: what she does for income and her diary of income and costs.

Row-level security: each row belongs to its group. Who inside the group may read them (only she,
for the goals and the diary) is routes/access.py's OWN rule.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLES = ("planner_goal", "planner_enrolment", "livelihood_activity", "livelihood_entry")


def _owned() -> list[sa.Column]:
    return [sa.Column("id", sa.String(ID), primary_key=True),
            sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
            sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id"), nullable=False)]


def _stamp() -> list[sa.Column]:
    return [sa.Column("created_by", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)]


def upgrade() -> None:
    op.create_table(
        "planner_goal", *_owned(),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("utterance", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("replaces", sa.String(ID), nullable=True),
        *_stamp(),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="planner_goal_amount_positive"))
    op.create_table(
        "planner_enrolment", *_owned(),
        sa.Column("scheme", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=True),
        sa.Column("enrolled_on", sa.Date(), nullable=True),
        sa.Column("valid_until", sa.Date(), nullable=True),
        *_stamp(),
        sa.CheckConstraint("amount IS NULL OR amount >= 0", name="planner_enrolment_amount"))
    op.create_table(
        "livelihood_activity", *_owned(),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        *_stamp())
    op.create_table(
        "livelihood_entry", *_owned(),
        sa.Column("activity_id", sa.String(ID), sa.ForeignKey("livelihood_activity.id"), nullable=True),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("note", sa.String(), nullable=False),
        sa.Column("utterance", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        *_stamp(),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount > 0", name="livelihood_entry_amount_positive"),
        sa.CheckConstraint("direction IN ('in', 'out')", name="livelihood_entry_direction"))
    rule = "app_scope_allows(group_id)"
    for table in TABLES:
        op.create_index(f"ix_{table}_group_id", table, ["group_id"])
        op.create_index(f"ix_{table}_member_id", table, ["member_id"])
        op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {table} TO {APP_ROLE}")
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
