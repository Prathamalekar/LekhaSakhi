"""sync: the phones' signed events and the change feed (app.sync).

- device_event: every signed event a phone sent whose signature, hash and place in the phone's
  chain checked out; accepted or refused, with the answer it got. Append-only: a phone's events
  form a hash chain (seq from 1, each naming the previous one's hash).
- change: what changed, in order, for phones to catch up (`GET /api/sync/changes?cursor=`). A
  row gets its seq when its transaction commits, under a short lock, so seq follows commit order
  and a phone reading from a cursor never skips a row that committed late.

Row-level security: every row belongs to its group.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLES = ("device_event", "change")
SEQUENCE = "change_seq"


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "device_event",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("device_id", sa.String(ID), sa.ForeignKey("device.id"), nullable=False),
        sa.Column("person_id", sa.String(ID), nullable=False),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("meeting_id", sa.String(ID), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("prev_hash", sa.String(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        _stamp("at"),
        sa.Column("hash", sa.String(), nullable=False),
        sa.Column("envelope", sa.Text(), nullable=False),
        _stamp("received_at"),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=True),
        sa.Column("result", sa.Text(), nullable=False),
        sa.UniqueConstraint("device_id", "seq", name="device_event_chain"))
    op.create_index("ix_device_event_group_id", "device_event", ["group_id"])
    op.execute("CREATE TRIGGER device_event_append_only BEFORE UPDATE OR DELETE ON device_event "
               "FOR EACH ROW EXECUTE FUNCTION refuse_change()")

    op.execute(f"CREATE SEQUENCE {SEQUENCE}")
    op.create_table(
        "change",
        sa.Column("id", sa.String(ID), primary_key=True),
        sa.Column("seq", sa.BigInteger(), nullable=True),
        sa.Column("group_id", sa.String(ID), sa.ForeignKey("group.id"), nullable=False),
        sa.Column("entity", sa.String(), nullable=False),
        sa.Column("entity_id", sa.String(), nullable=False),
        sa.Column("op", sa.String(), nullable=False),
        sa.Column("member_id", sa.String(ID), nullable=True),
        _stamp("at"),
        sa.UniqueConstraint("seq", name="change_seq_unique"))
    op.create_index("ix_change_group_id", "change", ["group_id"])

    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON device_event TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON change TO {APP_ROLE}")
    op.execute(f"GRANT USAGE ON SEQUENCE {SEQUENCE} TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.drop_table("change")
    op.execute(f"DROP SEQUENCE {SEQUENCE}")
    op.drop_table("device_event")
