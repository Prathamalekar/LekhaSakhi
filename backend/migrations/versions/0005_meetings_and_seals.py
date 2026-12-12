"""meetings: number and type, the opening quorum, the cash count, close and seal.

- meeting gains number (1, 2, 3 per group), type (regular | cutoff), verified, opening_reason,
  note_counts, cash_reason, opened_at, closed_at, sealed_at. A new meeting starts "opening"
  until three office bearers sign; meetings already in the database keep their status.
- transaction.entry_id links a confirmed turn to the journal entry it posted.
- seal: one per meeting, chained per group, append-only.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def upgrade() -> None:
    for column in (
            sa.Column("number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("type", sa.String(), nullable=False, server_default="regular"),
            sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("opening_reason", sa.String(), nullable=False, server_default=""),
            sa.Column("note_counts", sa.String(), nullable=False, server_default="{}"),
            sa.Column("cash_reason", sa.String(), nullable=False, server_default=""),
            sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("sealed_at", sa.DateTime(timezone=True), nullable=True)):
        op.add_column("meeting", column)
    op.execute("SET LOCAL app.group_ids = '*'")
    op.execute("""UPDATE meeting SET number = n.number FROM (
                      SELECT id, row_number() OVER (PARTITION BY group_id ORDER BY date, id) AS number FROM meeting
                  ) n WHERE n.id = meeting.id""")
    for name in ("number", "type", "verified", "opening_reason", "note_counts", "cash_reason"):
        op.alter_column("meeting", name, server_default=None)

    op.add_column("transaction", sa.Column("entry_id", sa.String(ID), sa.ForeignKey("journal_entry.id"), nullable=True))

    op.create_table(
        "seal", sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("meeting_id", sa.String(ID), sa.ForeignKey("meeting.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False), sa.Column("payload", sa.String(), nullable=False),
        sa.Column("payload_hash", sa.String(), nullable=False), sa.Column("prev_seal_hash", sa.String(), nullable=False),
        sa.Column("proposal_id", sa.String(ID), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("group_id", "seq", name="seal_seq_unique"),
        sa.UniqueConstraint("meeting_id", name="seal_one_per_meeting"))
    op.create_index("ix_seal_group_id", "seal", ["group_id"])
    op.execute("CREATE TRIGGER seal_append_only BEFORE UPDATE OR DELETE ON seal "
               "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON seal TO {APP_ROLE}")
    op.execute("ALTER TABLE seal ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE seal FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY seal_in_scope ON seal USING (app_scope_allows(group_id)) "
               "WITH CHECK (app_scope_allows(group_id))")


def downgrade() -> None:
    op.drop_table("seal")
    op.drop_column("transaction", "entry_id")
    op.execute("SET LOCAL app.group_ids = '*'")
    op.execute("UPDATE meeting SET status = 'closed' WHERE status = 'sealed'")
    op.execute("UPDATE meeting SET status = 'open' WHERE status = 'opening'")
    for name in ("sealed_at", "closed_at", "opened_at", "cash_reason", "note_counts", "opening_reason", "verified",
                 "type", "number"):
        op.drop_column("meeting", name)
