"""trust and jobs: flags, disputes, data-rights requests, fingerprint publications, incidents,
and the record of every scheduled job's run.

- trust_flag: an odd pattern, a sync problem or broken books; once per group, rule and subject.
- dispute: a member disagrees with her record; settled in a meeting.
- data_request: access, correction, nominee or erasure of her data.
- fingerprint_publication: each try at sending a day's root to the public log. Append-only.
- incident: a security incident, its deadlines and steps. Belongs to no group.
- job_run: one row per job and slot; the unique key lets one worker run each slot.

Erasure (trust.data_rights) removes her name variants and voice-line PIN, so the app role may now
delete those rows too (it could already delete a voiceprint).

Row-level security: flags, disputes and data requests belong to their group. A publication holds
only hashes and an incident only the operator reads, so neither belongs to a group; a job run
holds counts only.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
GROUP_TABLES = ("trust_flag", "dispute", "data_request")
OTHER_TABLES = ("fingerprint_publication", "incident", "job_run")


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=False)


def _plain_id(name: str) -> sa.Column:
    return sa.Column(name, sa.String(ID), nullable=True)


def _text(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=nullable)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _index(table: str, *columns: str) -> None:
    for column in columns:
        op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    op.create_table(
        "trust_flag",
        _id(), _ref("group_id", "group"), _text("rule"), _text("subject"), _plain_id("meeting_id"),
        _plain_id("member_id"), _text("detail"), _text("status"), _stamp("first_seen_at"), _stamp("last_seen_at"),
        _text("cleared_by", nullable=True), _stamp("cleared_at", nullable=True), _text("note"),
        sa.UniqueConstraint("group_id", "rule", "subject", name="trust_flag_once"))
    _index("trust_flag", "group_id")

    op.create_table(
        "dispute",
        _id(), _ref("group_id", "group"), _ref("member_id", "member"), _plain_id("entry_id"), _text("said"),
        _text("status"), _text("opened_by"), _stamp("opened_at"), _plain_id("meeting_id"), _text("decision"),
        _text("decision_said"), _plain_id("proposal_id"), _text("resolved_by", nullable=True),
        _stamp("resolved_at", nullable=True))
    _index("dispute", "group_id", "member_id")

    op.create_table(
        "data_request",
        _id(), _ref("group_id", "group"), _ref("member_id", "member"), _text("kind"), _text("said"),
        _text("status"), _text("detail"), _plain_id("proposal_id"), _text("created_by"), _stamp("created_at"),
        _stamp("done_at", nullable=True))
    _index("data_request", "group_id", "member_id")

    op.create_table(
        "fingerprint_publication",
        _id(), sa.Column("day", sa.Date(), nullable=False), _text("root"), _text("destination"), _text("status"),
        _text("receipt"), _stamp("attempted_at"))
    _index("fingerprint_publication", "day")
    op.execute("CREATE TRIGGER fingerprint_publication_append_only BEFORE UPDATE OR DELETE ON fingerprint_publication "
               "FOR EACH ROW EXECUTE FUNCTION refuse_change()")

    op.create_table(
        "incident",
        _id(), _text("kind"), _text("summary"), _stamp("detected_at"),
        sa.Column("personal_data", sa.Boolean(), nullable=False), _text("groups"),
        sa.Column("members_affected", sa.Integer(), nullable=False), _text("steps"), _text("status"),
        _text("opened_by"), _stamp("created_at"), _stamp("closed_at", nullable=True))

    op.create_table(
        "job_run",
        _id(), _text("job"), _stamp("slot"), _text("status"), _text("worker"), _stamp("started_at"),
        _stamp("finished_at", nullable=True), _text("detail"),
        sa.UniqueConstraint("job", "slot", name="job_run_once"))

    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {', '.join(GROUP_TABLES)}, incident, job_run TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON fingerprint_publication TO {APP_ROLE}")
    op.execute(f"GRANT DELETE ON name_variant, member_pin TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    for table in GROUP_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    op.execute(f"REVOKE DELETE ON name_variant, member_pin FROM {APP_ROLE}")
    for table in reversed((*GROUP_TABLES, *OTHER_TABLES)):
        op.drop_table(table)
