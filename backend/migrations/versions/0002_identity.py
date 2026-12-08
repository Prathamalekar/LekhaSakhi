"""identity: people, roles, passkeys and single-use challenges.

Row-level security: a role belongs to its group. A person, her passkeys and her challenges are
visible to a scope only through a role in one of its groups ("*" sees all). Any scoped request
may create a person (she has no role yet, so nothing else can see her until one is granted).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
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


PERSON_IN_SCOPE = "app_person_in_scope"
TABLES = ("person", "role", "passkey", "challenge")


def upgrade() -> None:
    op.create_table("person", _id(), _text("name"), _text("phone", nullable=True), _stamp("created_at"))
    op.create_table(
        "role", _id(), _ref("person_id", "person"), _ref("group_id", "group"), _text("role"),
        _ref("member_id", "member", nullable=True), _text("resolution"), _text("granted_by"),
        _stamp("started_at"), _stamp("ended_at", nullable=True))
    op.create_index("ix_role_person_id", "role", ["person_id"])
    op.create_index("ix_role_group_id", "role", ["group_id"])
    op.create_table(
        "passkey", _id(), _ref("person_id", "person"), _text("credential_id"), _text("public_key"),
        sa.Column("sign_count", sa.Integer(), nullable=False), _text("transports"), _text("device_label"),
        _stamp("created_at"), _stamp("revoked_at", nullable=True),
        sa.UniqueConstraint("credential_id", name="passkey_credential_id_unique"))
    op.create_index("ix_passkey_person_id", "passkey", ["person_id"])
    op.create_table(
        "challenge", _id(), _ref("person_id", "person"), _text("purpose"), _text("payload_hash", nullable=True),
        _text("challenge"), _stamp("created_at"), _stamp("expires_at"), _stamp("used_at", nullable=True),
        sa.UniqueConstraint("challenge", name="challenge_unique"))
    op.create_index("ix_challenge_person_id", "challenge", ["person_id"])

    op.execute(f"""
        CREATE FUNCTION {PERSON_IN_SCOPE}(person_id varchar) RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT coalesce(current_setting('app.group_ids', true), '') = '*'
                OR EXISTS (SELECT 1 FROM role r WHERE r.person_id = $1 AND app_scope_allows(r.group_id))
        $$
    """)
    op.execute(f'GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {", ".join(TABLES)} TO {APP_ROLE}')
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
    op.execute("CREATE POLICY role_in_scope ON role USING (app_scope_allows(group_id)) "
               "WITH CHECK (app_scope_allows(group_id))")
    op.execute(f"CREATE POLICY person_in_scope ON person USING ({PERSON_IN_SCOPE}(id))")
    op.execute("CREATE POLICY person_insert ON person FOR INSERT "
               "WITH CHECK (coalesce(current_setting('app.group_ids', true), '') <> '')")
    for table in ("passkey", "challenge"):
        op.execute(f"CREATE POLICY {table}_in_scope ON {table} USING ({PERSON_IN_SCOPE}(person_id)) "
                   f"WITH CHECK ({PERSON_IN_SCOPE}(person_id))")


def downgrade() -> None:
    for table in ("challenge", "passkey", "role", "person"):
        op.drop_table(table)
    op.execute(f"DROP FUNCTION IF EXISTS {PERSON_IN_SCOPE}(varchar)")
