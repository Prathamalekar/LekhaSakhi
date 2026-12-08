"""ledger: double-entry books with a hash chain. Member balances move from columns into postings.

- account, journal_entry and posting. journal_entry and posting are append-only (trigger);
  an account's code, kind, head, member and group never change (trigger); only closed_at may.
- Existing data: each group's balances (members' savings and loans, earnings from before the
  app plus confirmed interest and fines) become one opening entry, then the old columns
  member.savings_total, member.loan_principal and group.opening_earnings are dropped.
  The downgrade puts them back, filled from the postings.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-08
"""

from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

from app.core.ids import new_id
from app.ledger.chain import GENESIS, entry_hash

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

APP_ROLE = "lekhasakhi_app"
ID = 26
MIGRATED_BY = "migration-0003"


def _id() -> sa.Column:
    return sa.Column("id", sa.String(ID), primary_key=True)


def _ref(name: str, table: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID), sa.ForeignKey(f"{table}.id"), nullable=nullable)


def _stamp(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _text(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(), nullable=nullable)


def _tables() -> None:
    op.create_table(
        "account", _id(), _ref("group_id", "group"), _text("code"), _text("kind"), _text("head"),
        _ref("member_id", "member", nullable=True), _text("savings_type", nullable=True), _text("name"),
        _stamp("opened_at"), _stamp("closed_at", nullable=True),
        sa.UniqueConstraint("group_id", "code", name="account_code_unique"))
    op.create_index("ix_account_group_id", "account", ["group_id"])
    op.create_table(
        "journal_entry", _id(), _ref("group_id", "group"), sa.Column("seq", sa.Integer(), nullable=False),
        _text("idempotency_key"), _text("kind"), _text("narration"), _ref("meeting_id", "meeting", nullable=True),
        _ref("member_id", "member", nullable=True), sa.Column("proposal_id", sa.String(ID), nullable=True),
        sa.Column("reverses_id", sa.String(ID), nullable=True), _text("created_by"), _stamp("created_at"),
        _text("prev_hash"), _text("hash"),
        sa.UniqueConstraint("group_id", "seq", name="journal_entry_seq_unique"),
        sa.UniqueConstraint("group_id", "idempotency_key", name="journal_entry_key_unique"))
    op.create_index("ix_journal_entry_group_id", "journal_entry", ["group_id"])
    op.create_index("ix_journal_entry_meeting_id", "journal_entry", ["meeting_id"])
    op.create_table(
        "posting", _id(), _ref("entry_id", "journal_entry"), sa.Column("line", sa.Integer(), nullable=False),
        _ref("account_id", "account"),
        sa.Column("debit", sa.Integer(), nullable=False), sa.Column("credit", sa.Integer(), nullable=False),
        sa.CheckConstraint("debit >= 0", name="debit_whole_rupees"),
        sa.CheckConstraint("credit >= 0", name="credit_whole_rupees"),
        sa.CheckConstraint("(debit = 0) <> (credit = 0)", name="posting_one_side"),
        sa.UniqueConstraint("entry_id", "line", name="posting_line_unique"))
    op.create_index("ix_posting_entry_id", "posting", ["entry_id"])
    op.create_index("ix_posting_account_id", "posting", ["account_id"])


def _security() -> None:
    for table in ("journal_entry", "posting"):
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   "FOR EACH ROW EXECUTE FUNCTION refuse_change()")
    op.execute("""
        CREATE FUNCTION account_fixed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.id, NEW.group_id, NEW.code, NEW.kind, NEW.head, NEW.member_id, NEW.savings_type)
               IS DISTINCT FROM (OLD.id, OLD.group_id, OLD.code, OLD.kind, OLD.head, OLD.member_id, OLD.savings_type)
            THEN
                RAISE EXCEPTION 'an account''s code, kind and owner never change';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("CREATE TRIGGER account_fixed BEFORE UPDATE ON account FOR EACH ROW EXECUTE FUNCTION account_fixed()")
    op.execute("CREATE TRIGGER account_kept BEFORE DELETE ON account FOR EACH ROW EXECUTE FUNCTION refuse_change()")

    op.execute(f"GRANT SELECT, INSERT, TRUNCATE ON account, journal_entry, posting TO {APP_ROLE}")
    op.execute(f"GRANT UPDATE (closed_at) ON account TO {APP_ROLE}")
    rules = {"account": "app_scope_allows(group_id)", "journal_entry": "app_scope_allows(group_id)",
             "posting": "EXISTS (SELECT 1 FROM journal_entry e WHERE e.id = entry_id)"}
    for table, rule in rules.items():
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(f'CREATE POLICY {table}_in_scope ON "{table}" USING ({rule}) WITH CHECK ({rule})')


def _bring_forward() -> None:
    """Each group's balances today become its first journal entry (raw SQL: no app models)."""
    conn = op.get_bind()
    conn.execute(sa.text("SET LOCAL app.group_ids = '*'"))     # see every group even without superuser
    groups = conn.execute(sa.text('SELECT id, opening_earnings FROM "group" ORDER BY id')).all()
    for group_id, opening_earnings in groups:
        accounts: dict[str, str] = {}

        def account(code: str, kind: str, head: str, name: str, member_id: str | None = None,
                    savings_type: str | None = None) -> str:
            accounts[code] = new_id()
            conn.execute(sa.text(
                "INSERT INTO account (id, group_id, code, kind, head, member_id, savings_type, name, opened_at) "
                "VALUES (:id, :g, :code, :kind, :head, :m, :st, :name, now())"),
                {"id": accounts[code], "g": group_id, "code": code, "kind": kind, "head": head, "m": member_id,
                 "st": savings_type, "name": name})
            return code

        account("cash", "asset", "cash", "Cash and bank")
        account("income:interest", "income", "interest_income", "Interest on loans")
        account("income:fine", "income", "fine_income", "Fines")
        account("equity:earnings", "equity", "earnings", "Earnings brought forward")
        members = conn.execute(sa.text("SELECT id, savings_total, loan_principal FROM member WHERE group_id = :g "
                                       "ORDER BY id"), {"g": group_id}).all()
        earned = conn.execute(sa.text(
            'SELECT coalesce(sum(t.amount), 0) FROM "transaction" t JOIN meeting m ON m.id = t.meeting_id '
            "WHERE m.group_id = :g AND t.status = 'confirmed' AND t.type IN ('interest', 'fine')"),
            {"g": group_id}).scalar()
        lines: list[tuple[str, int, int]] = []
        for member_id, savings, loan in members:
            if not (savings or loan):
                continue                  # her accounts open with her first posting
            account(f"savings:compulsory:{member_id}", "liability", "savings", "Savings", member_id, "compulsory")
            account(f"loan:{member_id}", "asset", "loan", "Loan", member_id)
            if loan:
                lines.append((f"loan:{member_id}", loan, 0))
            if savings:
                lines.append((f"savings:compulsory:{member_id}", 0, savings))
        earnings = opening_earnings + int(earned)
        if earnings:
            lines.append(("equity:earnings", 0, earnings))
        cash = sum(c for _, _, c in lines) - sum(d for _, d, _ in lines)
        if not lines:
            continue
        lines.insert(0, ("cash", cash, 0) if cash >= 0 else ("cash", 0, -cash))
        created_at = datetime.now(timezone.utc)
        entry_id, key = new_id(), "opening:brought-forward"
        digest = entry_hash(group_id=group_id, seq=1, idempotency_key=key, kind="opening",
                            narration="Balances brought forward", meeting_id=None, member_id=None,
                            proposal_id=None, reverses_id=None, created_by=MIGRATED_BY, created_at=created_at,
                            prev_hash=GENESIS, lines=lines)
        conn.execute(sa.text(
            "INSERT INTO journal_entry (id, group_id, seq, idempotency_key, kind, narration, created_by, created_at, "
            "prev_hash, hash) VALUES (:id, :g, 1, :key, 'opening', 'Balances brought forward', :by, :at, :prev, :hash)"),
            {"id": entry_id, "g": group_id, "key": key, "by": MIGRATED_BY, "at": created_at, "prev": GENESIS,
             "hash": digest})
        for number, (code, debit, credit) in enumerate(lines, start=1):
            conn.execute(sa.text("INSERT INTO posting (id, entry_id, line, account_id, debit, credit) "
                                 "VALUES (:id, :e, :n, :a, :d, :c)"),
                         {"id": new_id(), "e": entry_id, "n": number, "a": accounts[code], "d": debit, "c": credit})


def upgrade() -> None:
    _tables()
    _security()
    _bring_forward()
    op.drop_column("member", "savings_total")
    op.drop_column("member", "loan_principal")
    op.drop_column("group", "opening_earnings")


def _balance(code_rule: str, sign: str) -> str:
    return (f"(SELECT coalesce(sum({sign}), 0) FROM posting p JOIN account a ON a.id = p.account_id "
            f"WHERE {code_rule})")


def downgrade() -> None:
    op.execute("SET LOCAL app.group_ids = '*'")
    op.add_column("member", sa.Column("savings_total", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("member", sa.Column("loan_principal", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group", sa.Column("opening_earnings", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE member SET savings_total = " + _balance(
        "a.member_id = member.id AND a.head = 'savings'", "p.credit - p.debit")
        + ", loan_principal = " + _balance("a.member_id = member.id AND a.head = 'loan'", "p.debit - p.credit"))
    # Interest and fines earned in the app go back into the "earned before the app" figure.
    op.execute('UPDATE "group" SET opening_earnings = ' + _balance(
        "a.group_id = \"group\".id AND a.code IN ('equity:earnings', 'income:interest', 'income:fine')",
        "p.credit - p.debit") + ' - (SELECT coalesce(sum(t.amount), 0) FROM "transaction" t JOIN meeting m '
        "ON m.id = t.meeting_id WHERE m.group_id = \"group\".id AND t.status = 'confirmed' "
        "AND t.type IN ('interest', 'fine'))")
    for table, column in (("member", "savings_total"), ("member", "loan_principal"), ("group", "opening_earnings")):
        op.alter_column(table, column, server_default=None)
        op.create_check_constraint(f"{column}_whole_rupees", table, f"{column} >= 0")
    op.drop_table("posting")
    op.drop_table("journal_entry")
    op.drop_table("account")
    op.execute("DROP FUNCTION IF EXISTS account_fixed()")
