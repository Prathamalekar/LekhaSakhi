"""approvals: proposals and signatures. The voice-only "action" table is gone.

- A proposal's content (everything its hash covers) never changes: a trigger allows only its
  status, reason, result and decision times to move. Signatures are append-only.
- The old `action` rows (loans, withdrawals, deposits applied on a single "haan") are dropped:
  any money they moved is already in the books, and a pending one must now be asked again.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _text(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "proposal", _id(), _ref("group_id", "group"), _ref("meeting_id", "meeting", nullable=True), _text("kind"),
        _text("payload"), _text("payload_hash"), _ref("for_member_id", "member", nullable=True),
        _text("requested_by"), sa.Column("required_count", sa.Integer(), nullable=False), _text("required_roles"),
        _text("rules_version"), _text("status"), _text("reason"), _text("result"), _stamp("created_at"),
        _stamp("expires_at"), _stamp("decided_at", nullable=True), _stamp("executed_at", nullable=True))
    op.create_index("ix_proposal_group_id", "proposal", ["group_id"])
    op.create_index("ix_proposal_meeting_id", "proposal", ["meeting_id"])
    op.create_table(
        "signature", _id(), _ref("proposal_id", "proposal"), _ref("person_id", "person"), _text("role"),
        _text("decision"), _text("reason"), _ref("passkey_id", "passkey"), _text("challenge"),
        _text("authenticator_data"), _text("client_data_json"), _text("signature"), _stamp("signed_at"),
        sa.UniqueConstraint("proposal_id", "person_id", name="signature_one_per_person"))
    op.create_index("ix_signature_proposal_id", "signature", ["proposal_id"])

    op.execute("CREATE TRIGGER signature_append_only BEFORE UPDATE OR DELETE ON signature "
               "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute("""
        CREATE FUNCTION proposal_fixed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.id, NEW.group_id, NEW.meeting_id, NEW.kind, NEW.payload, NEW.payload_hash, NEW.for_member_id,
                NEW.requested_by, NEW.required_count, NEW.required_roles, NEW.rules_version, NEW.created_at,
                NEW.expires_at)
               IS DISTINCT FROM
               (OLD.id, OLD.group_id, OLD.meeting_id, OLD.kind, OLD.payload, OLD.payload_hash, OLD.for_member_id,
                OLD.requested_by, OLD.required_count, OLD.required_roles, OLD.rules_version, OLD.created_at,
                OLD.expires_at)
            THEN
                RAISE EXCEPTION 'a proposal''s content never changes';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("CREATE TRIGGER proposal_fixed BEFORE UPDATE ON proposal FOR EACH ROW EXECUTE FUNCTION proposal_fixed()")
    op.execute("CREATE TRIGGER proposal_kept BEFORE DELETE ON proposal FOR EACH ROW EXECUTE FUNCTION refuse_change()")

    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON proposal, signature TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (status, reason, result, decided_at, executed_at) ON proposal TO {APP_ROLE}")
    rules = {"proposal": "app_scope_allows(group_id)",
             "signature": "EXISTS (SELECT 1 FROM proposal p WHERE p.id = proposal_id)"}
    for table, rule in rules.items():
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')

    op.drop_table("action")


def downgrade() -> None:
    op.create_table(
        "action", _id(), _ref("meeting_id", "meeting", nullable=True), _ref("member_id", "member"),
        _text("kind"), sa.Column("amount", sa.Integer(), nullable=False), _text("status"), _text("question"),
        _stamp("created_at"), _stamp("decided_at", nullable=True),
        sa.CheckConstraint("amount >= 0", name="amount_whole_rupees"))
    op.create_index("ix_action_meeting_id", "action", ["meeting_id"])
    op.create_index("ix_action_member_id", "action", ["member_id"])
    op.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON "action" TO {APP_ROLE}')
    op.execute('ALTER TABLE "action" ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE "action" FORCE ROW LEVEL SECURITY')
    rule = "EXISTS (SELECT 1 FROM member p WHERE p.id = member_id)"
    op.execute(f'CREATE POLICY action_in_scope ON "action" USING ({rule}) WITH CHECK ({rule})')
    op.drop_table("signature")
    op.drop_table("proposal")
    op.execute("DROP FUNCTION IF EXISTS proposal_fixed()")
