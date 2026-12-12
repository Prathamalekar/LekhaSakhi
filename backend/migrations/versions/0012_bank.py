"""bank: transactions, statement rows (passbook and statement file), the treasurer's tasks, UPI requests.

- bank_transaction: LokOS's bank transaction (account, type, amount, date, mode, reference);
  its status moves (pending, posted, proposed, cancelled).
- bank_statement_line: one row the bank shows; stored once per account (its fingerprint), and
  matched to at most one journal entry per account.
- bank_task: a bank row the books do not have, or a balance that differs; one open task per row
  and one open balance difference per account.
- upi_request: a member's payment by UPI, matched to the bank's credit and confirmed by her.
- bank_account.upi_address: only where the bank gives the account one.

Row-level security: every row belongs to its group.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
TABLES = ("bank_transaction", "bank_statement_line", "bank_task", "upi_request")


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _plain_id(name: str) -> sa.Column:
    return sa.Column(name, sa.String(ID), nullable=True)


def _text(name: str) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=False)


def _int(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=nullable)


def _day(name: str) -> sa.Column:
    return sa.Column(name, sa.Date(), nullable=False)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _index(table: str, *columns: str) -> None:
    for column in columns:
        op.create_index(f"ix_{table}_{column}", table, [column])


def upgrade() -> None:
    op.add_column("bank_account", sa.Column("upi_address", sa.String(), nullable=True))

    op.create_table(
        "bank_transaction",
        _id(), _ref("group_id", "group"), _ref("bank_account_id", "bank_account"), _text("kind"), _int("amount"),
        _day("value_date"), _text("mode"), _text("reference"), _text("cheque_no"),
        _ref("to_account_id", "bank_account", nullable=True), _ref("meeting_id", "meeting", nullable=True),
        _text("status"), _plain_id("entry_id"), _plain_id("proposal_id"), _text("created_by"), _stamp("created_at"),
        _stamp("decided_at", nullable=True),
        sa.CheckConstraint("amount > 0", name="bank_transaction_amount_positive"))
    _index("bank_transaction", "group_id", "bank_account_id")

    op.create_table(
        "bank_statement_line",
        _id(), _ref("group_id", "group"), _ref("bank_account_id", "bank_account"), _text("source"),
        _day("value_date"), _text("narration"), _text("reference"), _text("cheque_no"), _text("direction"),
        _int("amount"), _int("balance", nullable=True), sa.Column("paise_rounded", sa.Boolean(), nullable=False),
        _text("fingerprint"), _text("status"), _plain_id("entry_id"), _stamp("matched_at", nullable=True),
        _text("created_by"), _stamp("created_at"),
        sa.CheckConstraint("amount > 0", name="bank_statement_line_amount_positive"),
        sa.CheckConstraint("direction IN ('in', 'out', '')", name="bank_statement_line_direction"),
        sa.UniqueConstraint("bank_account_id", "fingerprint", name="bank_statement_line_once"))
    _index("bank_statement_line", "group_id", "bank_account_id")
    op.create_index("bank_statement_line_one_match", "bank_statement_line", ["bank_account_id", "entry_id"],
                    unique=True, postgresql_where=sa.text("entry_id IS NOT NULL"))

    op.create_table(
        "bank_task",
        _id(), _ref("group_id", "group"), _ref("bank_account_id", "bank_account"), _text("kind"),
        _plain_id("statement_line_id"), _int("difference"), _day("raised_on"), _text("status"),
        _plain_id("assigned_to"), _text("note"), _stamp("created_at"), _stamp("done_at", nullable=True),
        _plain_id("done_by"))
    _index("bank_task", "group_id", "bank_account_id")
    op.create_index("bank_task_one_per_line", "bank_task", ["statement_line_id"], unique=True,
                    postgresql_where=sa.text("status = 'open' AND statement_line_id IS NOT NULL"))
    op.create_index("bank_task_one_balance", "bank_task", ["bank_account_id"], unique=True,
                    postgresql_where=sa.text("status = 'open' AND kind = 'balance_difference'"))

    op.create_table(
        "upi_request",
        _id(), _ref("group_id", "group"), _ref("bank_account_id", "bank_account"), _ref("member_id", "member"),
        _int("amount"), _text("purpose"), _text("status"), _plain_id("statement_line_id"), _plain_id("entry_id"),
        _text("created_by"), _stamp("created_at"), _stamp("paid_at", nullable=True),
        sa.CheckConstraint("amount > 0", name="upi_request_amount_positive"))
    _index("upi_request", "group_id", "member_id")

    op.execute(f"GRANT SELECT, INSERT, UPDATE, TRUNCATE ON {', '.join(TABLES)} TO {APP_ROLE}")
    rule = "app_scope_allows(group_id)"
    for table in TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    op.drop_column("bank_account", "upi_address")
