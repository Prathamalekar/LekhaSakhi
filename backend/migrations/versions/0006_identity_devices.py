"""identity: phones and sign-in sessions, consent, voice-line PINs, voiceprints, Aadhaar check
results and lost-phone recoveries.

Row-level security: a phone and its sessions are visible through the person's role in a scope's
group (app_person_in_scope); the rest belong to a group. Consent and Aadhaar check rows are
append-only. One active group phone per group (a unique partial index).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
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


def _text(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=nullable)


def _int(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False)


BY_PERSON = ("device", "device_session")
BY_GROUP = ("consent", "member_pin", "voiceprint", "identity_check", "recovery")
APPEND_ONLY = ("consent", "identity_check")
TABLES = BY_PERSON + BY_GROUP
INDEXES = {"device": ("person_id", "group_id"), "device_session": ("person_id", "device_id", "family_id"),
           "consent": ("group_id", "member_id"), "member_pin": ("group_id",), "voiceprint": ("group_id",),
           "identity_check": ("group_id", "member_id"), "recovery": ("group_id", "person_id")}


def upgrade() -> None:
    op.create_table(
        "device", _id(), _ref("person_id", "person"), _text("kind"), _ref("group_id", "group", nullable=True),
        _text("public_key"), _text("app_version"), _text("label"), _text("integrity"), _text("bound_by"),
        _stamp("bound_at"), _stamp("revoked_at", nullable=True), _text("revoked_by", nullable=True))
    op.create_table(
        "device_session", _id(), _ref("person_id", "person"), _ref("device_id", "device"),
        sa.Column("family_id", sa.String(ID), nullable=False), _text("access_hash"), _stamp("access_expires_at"),
        _text("refresh_hash"), _stamp("refresh_expires_at"), _stamp("created_at"),
        _stamp("replaced_at", nullable=True), _stamp("revoked_at", nullable=True),
        sa.UniqueConstraint("access_hash", name="device_session_access_unique"),
        sa.UniqueConstraint("refresh_hash", name="device_session_refresh_unique"))
    op.create_table(
        "consent", _id(), _ref("group_id", "group"), _ref("member_id", "member"), _text("purpose"), _text("action"),
        _text("notice_version"), _text("language"), _text("said"), _text("recorded_by"), _stamp("created_at"))
    op.create_table(
        "member_pin", _ref("member_id", "member", primary_key=True), _ref("group_id", "group"), _text("pin_hash"),
        _int("failed_tries"), _stamp("locked_at", nullable=True), _text("set_by"), _stamp("set_at"))
    op.create_table(
        "voiceprint", _ref("member_id", "member", primary_key=True), _ref("group_id", "group"),
        _text("sealed_embedding"), _text("model"), _int("samples"), _text("enrolled_by"), _stamp("enrolled_at"))
    op.create_table(
        "identity_check", _id(), _ref("group_id", "group"), _ref("member_id", "member"), _text("kind"),
        _text("method"), sa.Column("verified", sa.Boolean(), nullable=False), _text("reference"), _text("partner"),
        _text("checked_by"), _stamp("checked_at"))
    op.create_table(
        "recovery", _id(), _ref("group_id", "group"), _ref("person_id", "person"),
        sa.Column("proposal_id", sa.String(ID), nullable=False), _text("reason"), _text("requested_by"),
        _stamp("created_at"), _stamp("approved_at", nullable=True), _stamp("finished_at", nullable=True),
        _text("new_device_id", nullable=True))
    for table, columns in INDEXES.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index("device_one_group_phone", "device", ["group_id"], unique=True,
                    postgresql_where=sa.text("kind = 'group_phone' AND revoked_at IS NULL"))

    for table in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON {', '.join(TABLES)} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE ON device, device_session, member_pin, voiceprint, recovery TO {APP_ROLE}")
    op.execute(f"GRANT DELETE ON voiceprint TO {APP_ROLE}")
    for table in TABLES:
        rule = "app_person_in_scope(person_id)" if table in BY_PERSON else "app_scope_allows(group_id)"
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    for table in ("recovery", "identity_check", "voiceprint", "member_pin", "consent", "device_session", "device"):
        op.drop_table(table)
