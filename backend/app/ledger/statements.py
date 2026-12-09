"""The statements: `receipts_and_payments`, `income_and_expenditure` and `balance_sheet`
(`trial_balance` lives in ledger.positions). All are read from the postings, and they tie:

- receipts and payments: opening cash and bank + receipts - payments = closing cash and bank,
  which is the balance sheet's cash and bank on the last day;
- income and expenditure: its surplus over the life of the books is the balance sheet's
  "current surplus" until a year end moves it into surplus carried forward;
- balance sheet: assets = liabilities + equity, because every entry balances.

Members' accounts are shown as one line per kind (members' compulsory savings, loans to members);
the general ledger has each member's own account.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.time import INDIA_TZ
from .accounts import LIQUID_HEADS
from .books import check_dates
from .dates import after, day_start
from .models import ASSET, EQUITY, EXPENSE, INCOME, LIABILITY, Account, JournalEntry, Posting
from .positions import account_balances
from .postings import CLOSING, OPENING

BROUGHT_IN = "brought_in"            # balances from before the app (opening entries)


@dataclass(frozen=True)
class StatementLine:
    label: str                       # an account code, or a member head such as "savings:compulsory"
    name: str
    amount: int


@dataclass(frozen=True)
class ReceiptsAndPayments:
    start: date
    end: date
    opening: int                     # cash and bank at the start
    receipts: list[StatementLine]
    payments: list[StatementLine]
    closing: int                     # cash and bank at the end

    @property
    def total_receipts(self) -> int:
        return sum(r.amount for r in self.receipts)

    @property
    def total_payments(self) -> int:
        return sum(p.amount for p in self.payments)

    @property
    def ties(self) -> bool:
        return self.opening + self.total_receipts - self.total_payments == self.closing


@dataclass(frozen=True)
class IncomeAndExpenditure:
    start: date
    end: date
    income: list[StatementLine]
    expenditure: list[StatementLine]

    @property
    def total_income(self) -> int:
        return sum(i.amount for i in self.income)

    @property
    def total_expenditure(self) -> int:
        return sum(e.amount for e in self.expenditure)

    @property
    def surplus(self) -> int:
        return self.total_income - self.total_expenditure


@dataclass(frozen=True)
class BalanceSheet:
    on: date
    assets: list[StatementLine]
    liabilities: list[StatementLine]
    equity: list[StatementLine]

    @property
    def total_assets(self) -> int:
        return sum(a.amount for a in self.assets)

    @property
    def total_liabilities(self) -> int:
        return sum(x.amount for x in self.liabilities)

    @property
    def total_equity(self) -> int:
        return sum(e.amount for e in self.equity)

    @property
    def balanced(self) -> bool:
        return self.total_assets == self.total_liabilities + self.total_equity


MEMBER_HEADS = {"savings": "Members' savings", "loan": "Loans to members", "dividend_payable": "Dividend payable"}


def _label(account: Account) -> tuple[str, str]:
    """Members' accounts grouped by kind; the group's own accounts by code."""
    if account.member_id is not None:
        if account.head == "savings":
            kind = account.savings_type or "compulsory"
            return f"savings:{kind}", f"Members' {kind} savings"
        return account.head, MEMBER_HEADS.get(account.head, account.head)
    if account.head == "bank":
        return "bank", "Bank"
    return account.code, account.name


def _lines(amounts: dict[tuple[str, str], int]) -> list[StatementLine]:
    return [StatementLine(label, name, amount) for (label, name), amount in sorted(amounts.items()) if amount]


def _entries_in(session: Session, group_id: str, start: date, end: date, tz: str):
    """Every entry in the range with its (account, debit, credit) lines."""
    rows = session.exec(
        select(JournalEntry, Posting, Account).join(Posting, Posting.entry_id == JournalEntry.id)
        .join(Account, Account.id == Posting.account_id)
        .where(JournalEntry.group_id == group_id, JournalEntry.created_at >= day_start(start, tz),
               JournalEntry.created_at < after(end, tz))
        .order_by(JournalEntry.seq, Posting.line)).all()
    entries: dict[str, tuple[JournalEntry, list[tuple[Account, int, int]]]] = {}
    for entry, posting, account in rows:
        entries.setdefault(entry.id, (entry, []))[1].append((account, posting.debit, posting.credit))
    return list(entries.values())


def _liquid(session: Session, group_id: str, on: date, tz: str) -> int:
    return sum(amount for account, amount in account_balances(session, group_id, on, tz)
               if account.head in LIQUID_HEADS)


def receipts_and_payments(session: Session, group_id: str, start: date, end: date,
                          tz: str = INDIA_TZ) -> ReceiptsAndPayments:
    """`receipts_and_payments`: money that came into and went out of the cash box and the bank,
    by what it was for. Moving cash to the bank (or back) is neither."""
    check_dates(start, end)
    receipts: dict[tuple[str, str], int] = defaultdict(int)
    payments: dict[tuple[str, str], int] = defaultdict(int)
    for entry, lines in _entries_in(session, group_id, start, end, tz):
        if not any(account.head in LIQUID_HEADS for account, _, _ in lines):
            continue
        for account, d, c in lines:
            if account.head in LIQUID_HEADS:
                continue
            key = (BROUGHT_IN, "Balances brought in") if entry.kind == OPENING else _label(account)
            receipts[key] += c
            payments[key] += d
    return ReceiptsAndPayments(start, end, _liquid(session, group_id, start - timedelta(days=1), tz),
                               _lines(receipts), _lines(payments), _liquid(session, group_id, end, tz))


def income_and_expenditure(session: Session, group_id: str, start: date, end: date,
                           tz: str = INDIA_TZ) -> IncomeAndExpenditure:
    """`income_and_expenditure`: interest, fines and other income earned, less expenses and interest
    paid, in the range. The year-end transfer to surplus is not income or expenditure."""
    check_dates(start, end)
    income: dict[tuple[str, str], int] = defaultdict(int)
    spent: dict[tuple[str, str], int] = defaultdict(int)
    for entry, lines in _entries_in(session, group_id, start, end, tz):
        if entry.kind == CLOSING:
            continue
        for account, d, c in lines:
            if account.kind == INCOME:
                income[(account.code, account.name)] += c - d
            elif account.kind == EXPENSE:
                spent[(account.code, account.name)] += d - c
    return IncomeAndExpenditure(start, end, _lines(income), _lines(spent))


def balance_sheet(session: Session, group_id: str, on: date, tz: str = INDIA_TZ) -> BalanceSheet:
    """`balance_sheet`: what the group has and owes at the end of `on`. Income less expenses not yet
    carried to surplus shows as the current surplus."""
    sides: dict[str, dict[tuple[str, str], int]] = {ASSET: defaultdict(int), LIABILITY: defaultdict(int),
                                                    EQUITY: defaultdict(int)}
    current = 0
    for account, amount in account_balances(session, group_id, on, tz):
        if account.kind == INCOME:
            current += amount
        elif account.kind == EXPENSE:
            current -= amount
        else:
            sides[account.kind][_label(account)] += amount
    if current:
        sides[EQUITY][("current_surplus", "Surplus this year")] += current
    return BalanceSheet(on, _lines(sides[ASSET]), _lines(sides[LIABILITY]), _lines(sides[EQUITY]))
