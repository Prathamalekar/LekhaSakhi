"""Balances, always computed from the postings. Nothing here is stored, so nothing can drift.

`position_of` replaces the old stored member balances, and `group_totals` the khata's inputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func
from sqlmodel import Session, select

from .accounts import BANK, CASH, EARNINGS, EXPENSES, FINE, INTEREST, INTEREST_PAID, OTHER_INCOME
from .models import DEBIT_NORMAL, Account, Posting


@dataclass(frozen=True)
class Position:
    """Her full position: savings by type and loan principal."""
    savings: dict[str, int] = field(default_factory=dict)
    loan: int = 0

    @property
    def savings_total(self) -> int:
        return sum(self.savings.values())


@dataclass(frozen=True)
class GroupTotals:
    savings: int      # everyone's savings
    earnings: int     # earnings brought forward + interest + fines + other receipts - expenses
    loans_out: int    # loan principal with members
    cash: int         # the group fund, cash box and bank: what it can lend or pay out now


def _signed(account: Account, debits: int, credits: int) -> int:
    return debits - credits if account.kind in DEBIT_NORMAL else credits - debits


def account_balances(session: Session, group_id: str) -> list[tuple[Account, int]]:
    """Every account of the group with its balance, in one query."""
    rows = session.exec(
        select(Account, func.coalesce(func.sum(Posting.debit), 0), func.coalesce(func.sum(Posting.credit), 0))
        .join(Posting, Posting.account_id == Account.id, isouter=True)
        .where(Account.group_id == group_id).group_by(Account.id).order_by(Account.code)).all()
    return [(account, _signed(account, int(d), int(c))) for account, d, c in rows]


def balance_of(session: Session, account: Account) -> int:
    d, c = session.exec(select(func.coalesce(func.sum(Posting.debit), 0), func.coalesce(func.sum(Posting.credit), 0))
                        .where(Posting.account_id == account.id)).one()
    return _signed(account, int(d), int(c))


def positions(session: Session, group_id: str) -> dict[str, Position]:
    """Every member's position, by member id."""
    savings: dict[str, dict[str, int]] = {}
    loans: dict[str, int] = {}
    for account, amount in account_balances(session, group_id):
        if account.member_id is None:
            continue
        savings.setdefault(account.member_id, {})
        if account.head == "savings":
            savings[account.member_id][account.savings_type or "compulsory"] = amount
        elif account.head == "loan":
            loans[account.member_id] = amount
    return {m: Position(savings.get(m, {}), loans.get(m, 0)) for m in set(savings) | set(loans)}


def position_of(session: Session, group_id: str, member_id: str) -> Position:
    return positions(session, group_id).get(member_id, Position())


def group_totals(session: Session, group_id: str) -> GroupTotals:
    totals = {"savings": 0, "loans_out": 0, "earnings": 0, "cash": 0}
    for account, amount in account_balances(session, group_id):
        if account.head == "savings":
            totals["savings"] += amount
        elif account.head == "loan":
            totals["loans_out"] += amount
        elif account.code in (EARNINGS, INTEREST, FINE, OTHER_INCOME):
            totals["earnings"] += amount
        elif account.code in (EXPENSES, INTEREST_PAID):
            totals["earnings"] -= amount
        elif account.code in (CASH, BANK):
            totals["cash"] += amount
    return GroupTotals(**totals)


@dataclass(frozen=True)
class TrialBalance:
    rows: list[tuple[str, str, int, int]]   # (code, name, debit balance, credit balance)
    total_debit: int
    total_credit: int

    @property
    def balanced(self) -> bool:
        return self.total_debit == self.total_credit


def trial_balance(session: Session, group_id: str) -> TrialBalance:
    """Every account's balance on its own side. The two columns must be equal."""
    rows = []
    for account, amount in account_balances(session, group_id):
        if account.kind in DEBIT_NORMAL:
            d, c = (amount, 0) if amount >= 0 else (0, -amount)
        else:
            d, c = (0, amount) if amount >= 0 else (-amount, 0)
        rows.append((account.code, account.name, d, c))
    return TrialBalance(rows, sum(r[2] for r in rows), sum(r[3] for r in rows))
