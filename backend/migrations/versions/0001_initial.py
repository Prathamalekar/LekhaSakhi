"""The first PostgreSQL schema: today's tables with ULID ids, plus the audit log.

- Every record id is a ULID (26 characters, app.core.ids), no longer an integer.
- Money columns are INTEGER (PostgreSQL refuses fractions) with a CHECK that they are not negative.
- Every time is stored with its time zone.
- event and audit_log are append-only: a trigger refuses UPDATE and DELETE.
- Row-level security: the role lekhasakhi_app sees only rows of the groups in the setting
  app.group_ids ("*" for every group; unset or empty for none). See app.core.database.

Revision ID: 0001
Revises:
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False, primary_key: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable, primary_key=primary_key)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _whole_rupees(column: str, *, nullable: bool = False) -> sa.CheckConstraint:
    rule = f"{column} IS NULL OR {column} >= 0" if nullable else f"{column} >= 0"
    return sa.CheckConstraint(rule, name=f"{column}_whole_rupees")


def _text(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=nullable)


def _tables() -> None:
    op.create_table(
        "group", _id(), _text("name"),
        sa.Column("savings_per_meeting", sa.Integer(), nullable=False),
        sa.Column("interest_rate_percent_per_month", sa.Integer(), nullable=False),
        _text("meeting_frequency"),
        sa.Column("opening_earnings", sa.Integer(), nullable=False),
        _whole_rupees("savings_per_meeting"), _whole_rupees("opening_earnings"))
    op.create_table(
        "member", _id(), _ref("group_id", "group"), _text("name_roman"), _text("name_devanagari"),
        _text("aliases"),
        sa.Column("savings_total", sa.Integer(), nullable=False),
        sa.Column("loan_principal", sa.Integer(), nullable=False),
        _whole_rupees("savings_total"), _whole_rupees("loan_principal"))
    op.create_index("ix_member_group_id", "member", ["group_id"])
    op.create_table(
        "meeting", _id(), _ref("group_id", "group"),
        sa.Column("date", sa.Date(), nullable=False), _text("status"),
        sa.Column("expected_cash", sa.Integer(), nullable=True),
        sa.Column("counted_cash", sa.Integer(), nullable=True),
        _whole_rupees("expected_cash", nullable=True), _whole_rupees("counted_cash", nullable=True))
    op.create_index("ix_meeting_group_id", "meeting", ["group_id"])
    op.create_table(
        "attendance", _ref("meeting_id", "meeting", primary_key=True), _ref("member_id", "member", primary_key=True),
        sa.Column("present", sa.Boolean(), nullable=False))
    op.create_table(
        "transaction", _id(), _ref("meeting_id", "meeting"), _ref("member_id", "member"), _text("type"),
        sa.Column("amount", sa.Integer(), nullable=False), _text("status"),
        _text("transcript", nullable=True), _text("alternatives", nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True), _text("source"), _stamp("created_at"),
        _whole_rupees("amount"))
    op.create_index("ix_transaction_meeting_id", "transaction", ["meeting_id"])
    op.create_index("ix_transaction_member_id", "transaction", ["member_id"])
    op.create_table(
        "event", _id(), _ref("meeting_id", "meeting", nullable=True), _ref("member_id", "member", nullable=True),
        _text("kind"), _text("detail"), _stamp("created_at"))
    op.create_index("ix_event_meeting_id", "event", ["meeting_id"])
    op.create_table(
        "utterance", _id(), _ref("meeting_id", "meeting"), sa.Column("seq", sa.Integer(), nullable=False),
        _text("kind"), _ref("member_id", "member", nullable=True), _text("text"), _text("alternatives"),
        sa.Column("confidence", sa.Float(), nullable=True), _stamp("spoken_at"), _text("source"))
    op.create_index("ix_utterance_meeting_id", "utterance", ["meeting_id"])
    op.create_table(
        "meeting_notes", _id(), _ref("meeting_id", "meeting"), sa.Column("version", sa.Integer(), nullable=False),
        _text("status"), _text("drafted_by"), _text("prompt_version"), _text("schema_version"),
        _text("notes_json"), _stamp("created_at"), _stamp("approved_at", nullable=True))
    op.create_index("ix_meeting_notes_meeting_id", "meeting_notes", ["meeting_id"])
    op.create_table(
        "action", _id(), _ref("meeting_id", "meeting", nullable=True), _ref("member_id", "member"),
        _text("kind"), sa.Column("amount", sa.Integer(), nullable=False), _text("status"), _text("question"),
        _stamp("created_at"), _stamp("decided_at", nullable=True),
        _whole_rupees("amount"))
    op.create_index("ix_action_meeting_id", "action", ["meeting_id"])
    op.create_index("ix_action_member_id", "action", ["member_id"])
    op.create_table(
        "audit_log", _id(), _stamp("created_at"), _text("kind"), _text("actor"), _text("target"), _text("detail"))


APPEND_ONLY = ("event", "audit_log")

# Each scoped table, and the rule that says whether the current scope may see a row.
_IN_MEETING = "EXISTS (SELECT 1 FROM meeting m WHERE m.id = meeting_id)"
_OF_MEMBER = "EXISTS (SELECT 1 FROM member p WHERE p.id = member_id)"
SCOPED = {
    "group": "app_scope_allows(id)",
    "member": "app_scope_allows(group_id)",
    "meeting": "app_scope_allows(group_id)",
    "attendance": _IN_MEETING,
    "transaction": _IN_MEETING,
    "utterance": _IN_MEETING,
    "meeting_notes": _IN_MEETING,
    "action": _OF_MEMBER,
    # An event belongs to its meeting, or else to its member; one with neither only to "every group".
    "event": (f"CASE WHEN meeting_id IS NOT NULL THEN {_IN_MEETING} "
              f"WHEN member_id IS NOT NULL THEN {_OF_MEMBER} "
              "ELSE coalesce(current_setting('app.group_ids', true), '') = '*' END"),
}


def _security() -> None:
    op.execute("""
        CREATE FUNCTION refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% history is append-only', TG_TABLE_NAME;
        END $$
    """)
    for table in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")

    op.execute("""
        CREATE FUNCTION app_scope_allows(group_id varchar) RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT CASE coalesce(current_setting('app.group_ids', true), '')
                WHEN '*' THEN true
                WHEN '' THEN false
                ELSE group_id = ANY (string_to_array(current_setting('app.group_ids', true), ','))
            END
        $$
    """)

    # The role every request runs as (SET LOCAL ROLE). Roles belong to the whole server, so it
    # may already exist from another database on the same server.
    op.execute(f"""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} NOLOGIN;
            END IF;
        END $$
    """)
    op.execute(f"GRANT {APP_ROLE} TO CURRENT_USER")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    tables = ", ".join(f'"{t}"' for t in SCOPED if t != "event")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON {tables} TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON event TO {APP_ROLE}")   # TRUNCATE: the demo reset only
    op.execute(f"GRANT INSERT ON audit_log TO {APP_ROLE}")

    for table, rule in SCOPED.items():
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def upgrade() -> None:
    _tables()
    _security()


def downgrade() -> None:
    for table in ("audit_log", "action", "meeting_notes", "utterance", "event", "transaction",
                  "attendance", "meeting", "member", "group"):
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS app_scope_allows(varchar)")
    op.execute("DROP FUNCTION IF EXISTS refuse_change()")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}")
    # The role itself stays: it belongs to the server and other databases may use it.
