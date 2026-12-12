"""loans: requests, loans, schedules and instalments, the group's own loans and their repayments.

- loan_request: LokOS's loan request fields; its status moves (draft, requested, appraised,
  approved or declined, proposed, disbursed; cancelled or lapsed).
- loan: one loan paid out by an approved proposal; its status moves (active, closed, written off).
- loan_schedule, loan_instalment: a loan's terms and instalments by version. Append-only: a
  reschedule adds a version.
- group_loan: the group's loan from its VO, CLF or bank (LokOS "New Borrowings"); status moves.
- group_loan_payment: each repayment, made by an approved proposal. Append-only.

Row-level security: every row belongs to its group.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
APPEND_ONLY = ("loan_schedule", "loan_instalment", "group_loan_payment")
CHANGING = ("loan_request", "loan", "group_loan")


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _plain_id(name: str, *, nullable: bool = True, unique: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), nullable=nullable, unique=unique)


def _text(name: str) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=False)


def _int(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=False)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "loan_request",
        _id(), _ref("group_id", "group"), _ref("member_id", "member"), _int("amount"), _text("purpose"),
        _text("category"), _int("period_months"), sa.Column("valid_until", sa.Date(), nullable=False),
        _text("utterance"), _text("status"), _text("appraisal"), _ref("decision_meeting_id", "meeting", nullable=True),
        _int("votes_yes"), _int("votes_no"), _int("votes_abstain"), _plain_id("proposal_id"), _plain_id("loan_id"),
        _text("requested_by"), _stamp("created_at"), _stamp("decided_at", nullable=True),
        sa.CheckConstraint("amount > 0", name="loan_request_amount_positive"),
        sa.CheckConstraint("period_months > 0", name="loan_request_period_positive"))
    op.create_index("ix_loan_request_group_id", "loan_request", ["group_id"])
    op.create_index("ix_loan_request_member_id", "loan_request", ["member_id"])

    op.create_table(
        "loan",
        _id(), _ref("group_id", "group"), _ref("member_id", "member"), _ref("request_id", "loan_request", nullable=True),
        _plain_id("proposal_id", nullable=False, unique=True), _ref("entry_id", "journal_entry"), _int("amount"),
        _text("fund_source"), _text("paid_from"), sa.Column("disbursed_on", sa.Date(), nullable=False),
        _text("status"), sa.Column("closed_on", sa.Date(), nullable=True), _plain_id("write_off_entry_id"),
        _stamp("created_at"),
        sa.CheckConstraint("amount > 0", name="loan_amount_positive"))
    op.create_index("ix_loan_group_id", "loan", ["group_id"])
    op.create_index("ix_loan_member_id", "loan", ["member_id"])

    op.create_table(
        "loan_schedule",
        _id(), _ref("loan_id", "loan"), _ref("group_id", "group"), _int("version"), _int("after_seq"),
        sa.Column("starts_on", sa.Date(), nullable=False), _int("principal"), _int("carried_interest"),
        _int("rate_num"), _int("rate_den"), _text("method"), _text("frequency"), _int("months"),
        _int("moratorium_months"), _plain_id("proposal_id"), _stamp("created_at"),
        sa.UniqueConstraint("loan_id", "version", name="loan_schedule_version_unique"),
        sa.CheckConstraint("principal >= 0", name="loan_schedule_principal_whole_rupees"))
    op.create_index("ix_loan_schedule_loan_id", "loan_schedule", ["loan_id"])

    op.create_table(
        "loan_instalment",
        _id(), _ref("schedule_id", "loan_schedule"), _ref("group_id", "group"), _int("number"),
        sa.Column("due_on", sa.Date(), nullable=False), _int("principal"), _int("interest"),
        sa.UniqueConstraint("schedule_id", "number", name="loan_instalment_number_unique"),
        sa.CheckConstraint("principal >= 0 AND interest >= 0", name="loan_instalment_whole_rupees"))
    op.create_index("ix_loan_instalment_schedule_id", "loan_instalment", ["schedule_id"])

    op.create_table(
        "group_loan",
        _id(), _ref("group_id", "group"), _ref("meeting_id", "meeting"), _text("institution"), _text("lender_name"),
        _text("account_last4"), _text("loan_type"), _text("fund_source"),
        sa.Column("effective_on", sa.Date(), nullable=False), sa.Column("disbursed_on", sa.Date(), nullable=False),
        _int("amount"), _int("rate_bp_per_year"), _int("period_months"), _int("moratorium_months"), _text("method"),
        _text("frequency"), _int("credit_limit"), _int("drawing_power"), sa.Column("renewal_on", sa.Date(), nullable=True),
        _text("mode"), _text("reference"), _text("status"), _plain_id("entry_id"), _text("created_by"),
        _stamp("created_at"), _stamp("decided_at", nullable=True),
        sa.CheckConstraint("amount > 0", name="group_loan_amount_positive"),
        sa.CheckConstraint("rate_bp_per_year >= 0", name="group_loan_rate"),
        sa.CheckConstraint("credit_limit >= 0 AND drawing_power >= 0", name="group_loan_limits"))
    op.create_index("ix_group_loan_group_id", "group_loan", ["group_id"])

    op.create_table(
        "group_loan_payment",
        _id(), _ref("group_id", "group"), _ref("group_loan_id", "group_loan"),
        _plain_id("proposal_id", nullable=False, unique=True), _ref("entry_id", "journal_entry"), _int("principal"),
        _int("interest"), _text("mode"), _text("reference"), sa.Column("paid_on", sa.Date(), nullable=False),
        _stamp("created_at"),
        sa.CheckConstraint("principal >= 0 AND interest >= 0", name="group_loan_payment_whole_rupees"))
    op.create_index("ix_group_loan_payment_group_loan_id", "group_loan_payment", ["group_loan_id"])

    for table in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON {', '.join(APPEND_ONLY)} TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {', '.join(CHANGING)} TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    for table in (*CHANGING, *APPEND_ONLY):
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    for table in ("group_loan_payment", "group_loan", "loan_instalment", "loan_schedule", "loan", "loan_request"):
        op.drop_table(table)
