"""meetings: recording device and closing balances, attendance reasons, turns, group transactions,
practice meetings.

- meeting gains the phone that recorded it and the books' cash and bank balances at close;
- attendance gains late, a reason, who paid for an absent member, and who marked it;
- turn: one member's turn, one active per device (a partial unique index);
- transaction gains the turn it was said in;
- group_transaction: bank deposits and withdrawals, VO repayments, expenses, grants, receipts;
- practice_meeting: training on a copy, never in the books.

Row-level security: a turn belongs to its meeting; the other two to their group.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
IN_MEETING = "EXISTS (SELECT 1 FROM meeting m WHERE m.id = meeting_id)"
SCOPED = {"turn": IN_MEETING, "group_transaction": "app_scope_allows(group_id)",
          "practice_meeting": "app_scope_allows(group_id)"}


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _text(name: str, *, default: str | None = None) -> sa.Column:
    # A plain string server_default is quoted by SQLAlchemy itself.
    return sa.Column(name, sa.String(), nullable=False, server_default=default)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.add_column("meeting", _ref("device_id", "device", nullable=True))
    op.add_column("meeting", sa.Column("closing_cash", sa.Integer(), nullable=True))
    op.add_column("meeting", sa.Column("closing_bank", sa.Integer(), nullable=True))

    op.add_column("attendance", sa.Column("late", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("attendance", _text("reason", default=""))
    op.add_column("attendance", _ref("paid_by_member_id", "member", nullable=True))
    op.add_column("attendance", sa.Column("marked_by", sa.String(), nullable=True))
    op.add_column("attendance", _stamp("marked_at", nullable=True))
    for column in ("late", "reason"):
        op.alter_column("attendance", column, server_default=None)

    op.create_table(
        "turn", _id(), _ref("meeting_id", "meeting"), _ref("member_id", "member"), _text("device"),
        _text("status"), _ref("paid_by_member_id", "member", nullable=True), _text("started_by"),
        _stamp("started_at"), _stamp("ended_at", nullable=True))
    op.create_index("ix_turn_meeting_id", "turn", ["meeting_id"])
    op.create_index("turn_one_active_per_device", "turn", ["device"], unique=True,
                    postgresql_where=sa.text("status = 'active'"))

    op.add_column("transaction", _ref("turn_id", "turn", nullable=True))
    op.create_index("ix_transaction_turn_id", "transaction", ["turn_id"])

    op.create_table(
        "group_transaction", _id(), _ref("group_id", "group"), _ref("meeting_id", "meeting"), _text("kind"),
        sa.Column("amount", sa.Integer(), nullable=False), sa.Column("interest", sa.Integer(), nullable=False),
        _text("mode"), _text("institution"), _text("reference"), _text("purpose"), _text("status"),
        _ref("entry_id", "journal_entry", nullable=True), _ref("proposal_id", "proposal", nullable=True),
        _text("created_by"), _stamp("created_at"), _stamp("decided_at", nullable=True),
        sa.CheckConstraint("amount > 0", name="group_transaction_amount_positive"),
        sa.CheckConstraint("interest >= 0", name="group_transaction_interest_whole_rupees"))
    op.create_index("ix_group_transaction_group_id", "group_transaction", ["group_id"])
    op.create_index("ix_group_transaction_meeting_id", "group_transaction", ["meeting_id"])

    op.create_table(
        "practice_meeting", _id(), _ref("group_id", "group"), _text("status"), _text("state"), _text("started_by"),
        _stamp("started_at"), _stamp("ended_at", nullable=True))
    op.create_index("ix_practice_meeting_group_id", "practice_meeting", ["group_id"])

    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON turn, group_transaction, practice_meeting TO {APP_ROLE}")
    for table, rule in SCOPED.items():
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table("practice_meeting")
    op.drop_table("group_transaction")
    op.drop_index("ix_transaction_turn_id", table_name="transaction")
    op.drop_column("transaction", "turn_id")
    op.drop_table("turn")
    for column in ("marked_at", "marked_by", "paid_by_member_id", "reason", "late"):
        op.drop_column("attendance", column)
    for column in ("closing_bank", "closing_cash", "device_id"):
        op.drop_column("meeting", column)
