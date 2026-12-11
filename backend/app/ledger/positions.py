"""Balances, always computed from the postings. Nothing here is stored, so nothing can drift.

`balance_of` and `position_of` take a date: the balance at the end of that India date.
`position_of` replaces the old stored member balances, and `group_totals` the khata's inputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func
from sqlmodel import Session, select

from ..core.time import INDIA_TZ, today
from .accounts import EARNINGS, EXPENSES, FINE, INTEREST, INTEREST_PAID, LIQUID_HEADS, OTHER_INCOME, WRITE_OFF
from .dates import after
from .models import DEBIT_NORMAL, Account, JournalEntry, Posting


@dataclass(frozen=True)
class Position:
    """Her full position: savings by type, loan principal, her declared dividend, and (when asked
    for) the interest and fines due at the next meeting."""
    savings: dict[str, int] = field(default_factory=dict)
    loan: int = 0
    dividend: int = 0                 # her share of the surplus, declared and not yet paid
    interest_due: int = 0
    fines_due: int = 0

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


def account_balances(session: Session, group_id: str, on: date | None = None,
                     tz: str = INDIA_TZ) -> list[tuple[Account, int]]:
    """Every account of the group with its balance (at the end of `on`, if given), in one query."""
    postings = select(Posting.account_id, Posting.debit, Posting.credit)
    if on is not None:
        postings = postings.join(JournalEntry, JournalEntry.id == Posting.entry_id) \
            .where(JournalEntry.created_at < after(on, tz))
    p = postings.subquery()
    rows = session.exec(
        select(Account, func.coalesce(func.sum(p.c.debit), 0), func.coalesce(func.sum(p.c.credit), 0))
        .join(p, p.c.account_id == Account.id, isouter=True)
        .where(Account.group_id == group_id).group_by(Account.id).order_by(Account.code)).all()
    return [(account, _signed(account, int(d), int(c))) for account, d, c in rows]


def balance_of(session: Session, account: Account, on: date | None = None, tz: str = INDIA_TZ) -> int:
    """`balance_of`: one account's balance, at the end of `on` (today's if not given)."""
    query = select(func.coalesce(func.sum(Posting.debit), 0), func.coalesce(func.sum(Posting.credit), 0)) \
        .where(Posting.account_id == account.id)
    if on is not None:
        query = query.join(JournalEntry, JournalEntry.id == Posting.entry_id) \
            .where(JournalEntry.created_at < after(on, tz))
    d, c = session.exec(query).one()
    return _signed(account, int(d), int(c))


def positions(session: Session, group_id: str, on: date | None = None) -> dict[str, Position]:
    """Every member's position, by member id."""
    savings: dict[str, dict[str, int]] = {}
    loans: dict[str, int] = {}
    dividends: dict[str, int] = {}
    for account, amount in account_balances(session, group_id, on):
        if account.member_id is None:
            continue
        savings.setdefault(account.member_id, {})
        if account.head == "savings":
            if amount or account.savings_type == "compulsory":
                savings[account.member_id][account.savings_type or "compulsory"] = amount
        elif account.head == "loan":
            loans[account.member_id] = amount
        elif account.head == "dividend_payable":
            dividends[account.member_id] = amount
    return {m: Position(savings.get(m, {}), loans.get(m, 0), dividends.get(m, 0))
            for m in set(savings) | set(loans)}


def position_of(session: Session, group_id: str, member_id: str, on: date | None = None, *,
                with_dues: bool = False) -> Position:
    """`position_of`: her savings by type, loan and dividend at the end of `on`. With `with_dues`,
    also the interest due on her loan at the next meeting (her loans' schedules, or the bylaws in
    force on that date) and the fines from earlier meetings she has not paid (meetings.agenda.fines_owed)."""
    position = positions(session, group_id, on).get(member_id, Position())
    if not with_dues:
        return position
    from ..loans.repayment import owed_now
    from ..meetings.agenda import fines_owed
    from ..registry.bylaws import bylaws_on, history
    from .engine import interest_due

    day = on or today()
    interest = 0
    if position.loan > 0 and history(session, group_id):
        rules = bylaws_on(session, group_id, day).rules
        owed = owed_now(session, group_id, member_id, day, rate_percent=rules.loan_interest_percent_per_month,
                        meetings_per_month=rules.meetings_per_month)
        interest = interest_due(position.loan, rules.loan_interest_percent_per_month, rules.meetings_per_month) \
            if owed is None else sum(amount for kind, amount in owed if kind == "interest")
    return Position(position.savings, position.loan, position.dividend, interest,
                    fines_owed(session, group_id, member_id, day))


def group_totals(session: Session, group_id: str) -> GroupTotals:
    totals = {"savings": 0, "loans_out": 0, "earnings": 0, "cash": 0}
    for account, amount in account_balances(session, group_id):
        if account.head == "savings":
            totals["savings"] += amount
        elif account.head == "loan":
            totals["loans_out"] += amount
        elif account.code in (EARNINGS, INTEREST, FINE, OTHER_INCOME):
            totals["earnings"] += amount
        elif account.code in (EXPENSES, INTEREST_PAID, WRITE_OFF):
            totals["earnings"] -= amount
        elif account.head in LIQUID_HEADS:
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


def trial_balance(session: Session, group_id: str, on: date | None = None) -> TrialBalance:
    """`trial_balance`: every account's balance on its own side, at the end of `on`. The two
    columns must be equal."""
    rows = []
    for account, amount in account_balances(session, group_id, on):
        if account.kind in DEBIT_NORMAL:
            d, c = (amount, 0) if amount >= 0 else (0, -amount)
        else:
            d, c = (0, amount) if amount >= 0 else (-amount, 0)
        rows.append((account.code, account.name, d, c))
    return TrialBalance(rows, sum(r[2] for r in rows), sum(r[3] for r in rows))


def meetings_with_savings(session: Session, group_id: str, meeting_ids: list[str]) -> set[str]:
    """Which of these meetings took in any member's savings (for the Panchasutra's regular saving)."""
    if not meeting_ids:
        return set()
    rows = session.exec(
        select(JournalEntry.meeting_id).join(Posting, Posting.entry_id == JournalEntry.id)
        .join(Account, Account.id == Posting.account_id)
        .where(JournalEntry.group_id == group_id, JournalEntry.meeting_id.in_(meeting_ids),
               Account.head == "savings", Posting.credit > 0).distinct()).all()
    return {r for r in rows if r}
