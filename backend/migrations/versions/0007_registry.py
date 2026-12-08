"""registry: LokOS-shaped profiles with versions, members' profile fields, name variants,
versioned bylaws, bank accounts, LGD places and cut-off sheets.

Data moves:
- each group's savings, interest rate and meeting frequency become its first bylaws version
  (from its first meeting's date, or today), and the columns are dropped from `group`;
- each group's current profile becomes its version 1;
- each member's aliases become name_variant rows, and the column is dropped.

Row-level security: every new table belongs to a group (app_scope_allows), except `location`,
which is reference data the same for everyone. Profile versions and bylaws are append-only.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09
"""

from __future__ import annotations

import json
from datetime import date

import sqlalchemy as sa
from alembic import op

from app.core.hashing import canonical_json
from app.core.ids import new_id

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
BY_GROUP = ("group_version", "bylaws", "name_variant", "bank_account", "cutoff_sheet")
APPEND_ONLY = ("group_version", "bylaws")
PROFILE_FIELDS = ("name", "kind", "shg_type", "special_tags", "formation_date", "promoted_by", "status",
                  "system_tag", "address", "lgd_code", "parent_id", "lokos_code", "lokos_code_on",
                  "approval_state", "approval_note")
RULE_DEFAULTS = {"meeting_day": "", "voluntary_savings": 0, "savings_interest_percent_per_year": 0,
                 "late_fine": 0, "absence_fine": 0, "max_loan": 0, "loan_multiple_of_savings": 0,
                 "large_loan_from": 10_000, "rounding": "half_up", "share_out": "proportional"}


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _text(name: str, *, nullable: bool = False, default: str | None = None) -> sa.Column:
    # A plain string server_default is quoted by SQLAlchemy itself.
    return sa.Column(name, sa.String(), nullable=nullable, server_default=default)


def _now():
    from app.core.time import now
    return now()


GROUP_COLUMNS = [
    lambda: _text("kind", default="shg"), lambda: _text("lokos_code", nullable=True),
    lambda: sa.Column("lokos_code_on", sa.Date(), nullable=True), lambda: _text("shg_type", nullable=True),
    lambda: _text("special_tags", default="[]"), lambda: sa.Column("formation_date", sa.Date(), nullable=True),
    lambda: _text("promoted_by", nullable=True), lambda: _text("status", default="active"),
    lambda: _text("approval_state", default="draft"), lambda: _text("approval_note", default=""),
    lambda: _text("system_tag", nullable=True), lambda: _text("address", default=""),
    lambda: _text("lgd_code", nullable=True), lambda: _ref("parent_id", "group", nullable=True),
    lambda: sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
]
MEMBER_COLUMNS = [
    lambda: _text("relation_name", default=""), lambda: _text("relation_type", default=""),
    lambda: _text("gender", default="female"), lambda: sa.Column("date_of_birth", sa.Date(), nullable=True),
    lambda: sa.Column("age_years", sa.Integer(), nullable=True), lambda: _text("language", default="hi"),
    lambda: _text("phones", default="[]"), lambda: _text("kyc_document_type", default=""),
    lambda: _text("kyc_id_type", default=""), lambda: _text("kyc_id_sealed", nullable=True),
    lambda: _text("kyc_id_last4", default=""), lambda: _text("insurance_type", default=""),
    lambda: sa.Column("insurance_valid_until", sa.Date(), nullable=True), lambda: _text("cadre_category", default=""),
    lambda: _text("cadre_role", default=""), lambda: _text("nominee_name", default=""),
    lambda: _text("nominee_relation", default=""), lambda: _text("photo_key", nullable=True),
    lambda: sa.Column("joined_on", sa.Date(), nullable=True), lambda: sa.Column("left_on", sa.Date(), nullable=True),
    lambda: _text("status", default="active"), lambda: _text("status_reason", default=""),
    lambda: sa.Column("settlement_pending", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    lambda: _text("lokos_code", nullable=True), lambda: sa.Column("lokos_code_on", sa.Date(), nullable=True),
]


def upgrade() -> None:
    op.create_table(
        "location", sa.Column("lgd_code", sa.String(12), primary_key=True), _text("level"), _text("name"),
        _text("name_local"), sa.Column("parent_code", sa.String(12), sa.ForeignKey("location.lgd_code"), nullable=True),
        _stamp("updated_at"))
    op.create_index("ix_location_level", "location", ["level"])
    op.create_index("ix_location_parent_code", "location", ["parent_code"])

    for column in GROUP_COLUMNS:
        op.add_column("group", column())
    for column in MEMBER_COLUMNS:
        op.add_column("member", column())
    op.create_index("group_lokos_code_unique", "group", ["lokos_code"], unique=True,
                    postgresql_where=sa.text("lokos_code IS NOT NULL"))
    op.create_index("member_lokos_code_unique", "member", ["lokos_code"], unique=True,
                    postgresql_where=sa.text("lokos_code IS NOT NULL"))

    op.create_table(
        "group_version", _id(), _ref("group_id", "group"), sa.Column("version", sa.Integer(), nullable=False),
        _text("profile"), _text("reason"), _text("changed_by"), _stamp("created_at"),
        sa.UniqueConstraint("group_id", "version", name="group_version_unique"))
    op.create_table(
        "bylaws", _id(), _ref("group_id", "group"), sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False), _text("rules"), _text("resolution"), _text("set_by"),
        _stamp("created_at"), sa.UniqueConstraint("group_id", "version", name="bylaws_version_unique"))
    op.create_table(
        "name_variant", _id(), _ref("group_id", "group"),
        sa.Column("member_id", sa.String(ID), sa.ForeignKey("member.id", ondelete="CASCADE"), nullable=False),
        _text("text"),
        _text("added_by"), _stamp("created_at"), sa.UniqueConstraint("member_id", "text", name="name_variant_unique"))
    op.create_table(
        "bank_account", _id(), _ref("group_id", "group"), _ref("member_id", "member", nullable=True),
        _text("bank_name"), _text("branch"), _text("ifsc"), _text("number_sealed"), _text("number_last4"),
        sa.Column("opened_on", sa.Date(), nullable=True), sa.Column("is_primary", sa.Boolean(), nullable=False),
        sa.Column("passbook_checked", sa.Boolean(), nullable=False), _text("added_by"), _stamp("created_at"),
        _stamp("closed_at", nullable=True))
    op.create_index("bank_account_one_primary_group", "bank_account", ["group_id"], unique=True,
                    postgresql_where=sa.text("member_id IS NULL AND is_primary AND closed_at IS NULL"))
    op.create_index("bank_account_one_primary_member", "bank_account", ["member_id"], unique=True,
                    postgresql_where=sa.text("member_id IS NOT NULL AND is_primary AND closed_at IS NULL"))
    op.create_table(
        "cutoff_sheet", _id(), _ref("group_id", "group"), sa.Column("cutoff_date", sa.Date(), nullable=False),
        _text("rows"), _text("totals"), _text("sheet_hash"), _text("confirmed"), _text("status"),
        _text("proposal_id", nullable=True), _ref("meeting_id", "meeting", nullable=True), _text("imported_by"),
        _stamp("created_at"), _stamp("verified_at", nullable=True))
    for table, columns in {"group_version": ("group_id",), "bylaws": ("group_id",),
                           "name_variant": ("group_id", "member_id"), "bank_account": ("group_id", "member_id"),
                           "cutoff_sheet": ("group_id",)}.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])

    _move_data_up()
    op.drop_constraint("savings_per_meeting_whole_rupees", "group", type_="check")
    for column in ("savings_per_meeting", "interest_rate_percent_per_month", "meeting_frequency"):
        op.drop_column("group", column)
    op.drop_column("member", "aliases")

    for table in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    # A member added by mistake (no money, no roles) may be removed, and her consent rows with
    # her: consent stays append-only, except when its member is already gone (the cascade).
    op.drop_constraint("consent_member_id_fkey", "consent", type_="foreignkey")
    op.create_foreign_key("consent_member_id_fkey", "consent", "member", ["member_id"], ["id"], ondelete="CASCADE")
    op.execute("DROP TRIGGER consent_append_only ON consent")
    op.execute("""
        CREATE FUNCTION consent_kept() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND NOT EXISTS (SELECT 1 FROM member WHERE id = OLD.member_id) THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'consent is append-only';
        END $$
    """)
    op.execute("CREATE TRIGGER consent_append_only BEFORE UPDATE OR DELETE ON consent "
               "FOR EACH ROW EXECUTE FUNCTION consent_kept()")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON {', '.join(BY_GROUP)} TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE ON bank_account, cutoff_sheet TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON location TO {APP_ROLE}")
    for table in BY_GROUP:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING (app_scope_allows(group_id)) '
                   f"WITH CHECK (app_scope_allows(group_id))")


def _move_data_up() -> None:
    conn = op.get_bind()
    groups = conn.execute(sa.text(
        'SELECT g.id, g.name, g.savings_per_meeting, g.interest_rate_percent_per_month, g.meeting_frequency, '
        '(SELECT min(m.date) FROM meeting m WHERE m.group_id = g.id) AS first_day FROM "group" g')).mappings().all()
    for g in groups:
        rules = {**RULE_DEFAULTS, "meeting_frequency": g["meeting_frequency"],
                 "compulsory_savings": g["savings_per_meeting"],
                 "loan_interest_percent_per_month": g["interest_rate_percent_per_month"]}
        conn.execute(sa.text("INSERT INTO bylaws (id, group_id, version, effective_from, rules, resolution, set_by, "
                             "created_at) VALUES (:id, :g, 1, :day, :rules, :res, 'migration', :at)"),
                     {"id": new_id(), "g": g["id"], "day": g["first_day"] or date.today(),
                      "rules": canonical_json(rules).decode("utf-8"),
                      "res": "Brought from the group's settings", "at": _now()})
        profile = {name: None for name in PROFILE_FIELDS}
        profile.update(name=g["name"], kind="shg", special_tags=[], status="active", address="",
                       approval_state="draft", approval_note="")
        conn.execute(sa.text("INSERT INTO group_version (id, group_id, version, profile, reason, changed_by, "
                             "created_at) VALUES (:id, :g, 1, :p, 'migrated', 'migration', :at)"),
                     {"id": new_id(), "g": g["id"], "p": canonical_json(profile).decode("utf-8"), "at": _now()})
    members = conn.execute(sa.text("SELECT id, group_id, name_roman, aliases FROM member")).mappings().all()
    for m in members:
        seen: set[str] = set()
        for text in [m["name_roman"].lower(), *json.loads(m["aliases"] or "[]")]:
            clean = " ".join(str(text).split())[:60]
            if clean and clean.lower() not in seen:
                seen.add(clean.lower())
                conn.execute(sa.text("INSERT INTO name_variant (id, group_id, member_id, text, added_by, created_at) "
                                     "VALUES (:id, :g, :m, :t, 'migration', :at)"),
                             {"id": new_id(), "g": m["group_id"], "m": m["id"], "t": clean, "at": _now()})


def downgrade() -> None:
    op.add_column("group", sa.Column("savings_per_meeting", sa.Integer(), nullable=True))
    op.add_column("group", sa.Column("interest_rate_percent_per_month", sa.Integer(), nullable=True))
    op.add_column("group", sa.Column("meeting_frequency", sa.String(), nullable=True))
    op.add_column("member", sa.Column("aliases", sa.String(), nullable=False, server_default=sa.text("'[]'")))
    conn = op.get_bind()
    for row in conn.execute(sa.text("SELECT DISTINCT ON (group_id) group_id, rules FROM bylaws "
                                    "ORDER BY group_id, version DESC")).mappings().all():
        rules = json.loads(row["rules"])
        conn.execute(sa.text('UPDATE "group" SET savings_per_meeting = :s, interest_rate_percent_per_month = :r, '
                             "meeting_frequency = :f WHERE id = :g"),
                     {"s": rules["compulsory_savings"], "r": rules["loan_interest_percent_per_month"],
                      "f": rules["meeting_frequency"], "g": row["group_id"]})
    # Her own name in lower case was added on the way up; aliases never held it.
    for row in conn.execute(sa.text("SELECT v.member_id, json_agg(v.text ORDER BY v.created_at, v.id) AS t "
                                    "FROM name_variant v JOIN member m ON m.id = v.member_id "
                                    "WHERE v.text <> lower(m.name_roman) GROUP BY v.member_id")).mappings().all():
        conn.execute(sa.text("UPDATE member SET aliases = :a WHERE id = :m"),
                     {"a": json.dumps(row["t"], ensure_ascii=False), "m": row["member_id"]})
    conn.execute(sa.text('UPDATE "group" SET savings_per_meeting = coalesce(savings_per_meeting, 100), '
                         "interest_rate_percent_per_month = coalesce(interest_rate_percent_per_month, 1), "
                         "meeting_frequency = coalesce(meeting_frequency, 'monthly')"))
    for column in ("savings_per_meeting", "interest_rate_percent_per_month", "meeting_frequency"):
        op.alter_column("group", column, nullable=False)
    op.create_check_constraint("savings_per_meeting_whole_rupees", "group", "savings_per_meeting >= 0")
    op.alter_column("member", "aliases", server_default=None)

    op.execute("DROP TRIGGER consent_append_only ON consent")
    op.execute("DROP FUNCTION consent_kept()")
    op.execute("CREATE TRIGGER consent_append_only BEFORE UPDATE OR DELETE ON consent "
               "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.drop_constraint("consent_member_id_fkey", "consent", type_="foreignkey")
    op.create_foreign_key("consent_member_id_fkey", "consent", "member", ["member_id"], ["id"])
    for table in ("cutoff_sheet", "bank_account", "name_variant", "bylaws", "group_version"):
        op.drop_table(table)
    op.drop_index("member_lokos_code_unique", table_name="member")
    op.drop_index("group_lokos_code_unique", table_name="group")
    for column in MEMBER_COLUMNS:
        op.drop_column("member", column().name)
    for column in GROUP_COLUMNS:
        op.drop_column("group", column().name)
    op.drop_table("location")
