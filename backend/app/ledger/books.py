"""The books auditors and LokOS expect: `cash_book`, `bank_book`, `loan_ledger`, `general_ledger`.

Each is read straight from the postings for a date range (entries belong to the India date they
were posted on, ledger.dates), starts from the balance the day before and runs a balance down
the rows, so its closing figure is the account's balance on the last day: the same number the
statements use.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.time import INDIA_TZ
from .accounts import CASH, INTEREST, INTEREST_PAID, LIQUID_HEADS, accounts_by_code
from .dates import after, day_start, entry_day
from .models import DEBIT_NORMAL, Account, JournalEntry, Posting
from .positions import balance_of


@dataclass(frozen=True)
class LedgerRow:
    day: date
    seq: int                      # the entry's number in the group's chain
    kind: str                     # turn | loan | reversal | opening | ...
    narration: str
    member_id: str | None
    debit: int
    credit: int
    balance: int                  # the account's balance after this row, on its normal side


@dataclass(frozen=True)
class AccountLedger:
    code: str
    name: str
    kind: str
    member_id: str | None
    opening: int
    rows: list[LedgerRow]
    closing: int

    @property
    def total_debit(self) -> int:
        return sum(r.debit for r in self.rows)

    @property
    def total_credit(self) -> int:
        return sum(r.credit for r in self.rows)


@dataclass(frozen=True)
class BookRow:
    day: date
    seq: int
    kind: str
    narration: str
    member_id: str | None
    account: str
    money_in: int
    money_out: int
    balance: int


@dataclass(frozen=True)
class Book:
    """The cash book or the bank book: money in, money out, and the balance after each."""
    name: str
    start: date
    end: date
    opening: int
    rows: list[BookRow]
    closing: int

    @property
    def total_in(self) -> int:
        return sum(r.money_in for r in self.rows)

    @property
    def total_out(self) -> int:
        return sum(r.money_out for r in self.rows)


@dataclass(frozen=True)
class LoanRow:
    day: date
    seq: int
    kind: str
    lent: int                     # principal given (to her), or received (by the group)
    repaid: int                   # principal repaid
    interest: int                 # interest paid in the same entry
    balance: int


@dataclass(frozen=True)
class LoanAccount:
    code: str
    name: str
    member_id: str | None         # her loan; None for the group's own borrowing
    opening: int
    rows: list[LoanRow]
    closing: int


@dataclass(frozen=True)
class LoanLedger:
    start: date
    end: date
    members: list[LoanAccount] = field(default_factory=list)       # loans the group gave
    borrowings: list[LoanAccount] = field(default_factory=list)    # loans the group took


def check_dates(start: date, end: date) -> None:
    if start > end:
        fail("bad_dates", "ledger_bad_dates", 422)


def _signed(account: Account, debit: int, credit: int) -> int:
    return debit - credit if account.kind in DEBIT_NORMAL else credit - debit


def _movements(session: Session, group_id: str, accounts: list[Account], start: date, end: date,
               tz: str) -> list[tuple[JournalEntry, Posting]]:
    if not accounts:
        return []
    return list(session.exec(
        select(JournalEntry, Posting).join(Posting, Posting.entry_id == JournalEntry.id)
        .where(JournalEntry.group_id == group_id,
               Posting.account_id.in_([a.id for a in accounts]),  # type: ignore[attr-defined]
               JournalEntry.created_at >= day_start(start, tz), JournalEntry.created_at < after(end, tz))
        .order_by(JournalEntry.seq, Posting.line)).all())


def account_ledgers(session: Session, group_id: str, accounts: list[Account], start: date, end: date,
                    tz: str = INDIA_TZ) -> list[AccountLedger]:
    """Each account's rows in the range, one row per entry (lines on the same account netted)."""
    check_dates(start, end)
    by_account: dict[str, list[tuple[JournalEntry, int, int]]] = defaultdict(list)
    for entry, posting in _movements(session, group_id, accounts, start, end, tz):
        rows = by_account[posting.account_id]
        if rows and rows[-1][0].id == entry.id:
            e, d, c = rows[-1]
            rows[-1] = (e, d + posting.debit, c + posting.credit)
        else:
            rows.append((entry, posting.debit, posting.credit))
    out = []
    for account in accounts:
        opening = balance_of(session, account, start - timedelta(days=1), tz)
        running, rows = opening, []
        for entry, d, c in by_account.get(account.id, []):
            running += _signed(account, d, c)
            rows.append(LedgerRow(entry_day(entry.created_at, tz), entry.seq, entry.kind, entry.narration,
                                  entry.member_id, d, c, running))
        out.append(AccountLedger(account.code, account.name, account.kind, account.member_id, opening, rows, running))
    return out


def _book(name: str, ledgers: list[AccountLedger], start: date, end: date) -> Book:
    rows = [(r, ledger.code) for ledger in ledgers for r in ledger.rows]
    rows.sort(key=lambda x: x[0].seq)
    opening = sum(ledger.opening for ledger in ledgers)
    running, out = opening, []
    for r, code in rows:
        running += r.debit - r.credit
        out.append(BookRow(r.day, r.seq, r.kind, r.narration, r.member_id, code, r.debit, r.credit, running))
    return Book(name, start, end, opening, out, running)


def cash_book(session: Session, group_id: str, start: date, end: date, tz: str = INDIA_TZ) -> Book:
    """`cash_book`: every rupee into and out of the cash box."""
    cash = accounts_by_code(session, group_id).get(CASH)
    return _book("cash", account_ledgers(session, group_id, [cash] if cash else [], start, end, tz), start, end)


def bank_book(session: Session, group_id: str, start: date, end: date, tz: str = INDIA_TZ) -> Book:
    """`bank_book`: every rupee into and out of the group's bank accounts, each row naming its account."""
    banks = [a for a in accounts_by_code(session, group_id).values() if a.head == "bank"]
    return _book("bank", account_ledgers(session, group_id, sorted(banks, key=lambda a: a.code), start, end, tz),
                 start, end)


def _interest_by_entry(session: Session, group_id: str, code: str, entry_ids: list[str]) -> dict[str, int]:
    account = accounts_by_code(session, group_id).get(code)
    if account is None or not entry_ids:
        return {}
    out: dict[str, int] = defaultdict(int)
    for p in session.exec(select(Posting).where(Posting.account_id == account.id,
                                                Posting.entry_id.in_(entry_ids))).all():  # type: ignore[attr-defined]
        out[p.entry_id] += p.debit + p.credit
    return out


def loan_ledger(session: Session, group_id: str, start: date, end: date, member_id: str | None = None,
                tz: str = INDIA_TZ) -> LoanLedger:
    """`loan_ledger`: each member's loan (given, repaid, interest paid with it, balance) and the
    group's own borrowings from its VO, CLF or bank. With `member_id`, her loan only."""
    accounts = accounts_by_code(session, group_id).values()
    loans = sorted((a for a in accounts if a.head == "loan" and (member_id is None or a.member_id == member_id)),
                   key=lambda a: a.code)
    borrowed = [] if member_id else sorted((a for a in accounts if a.head == "borrowing"), key=lambda a: a.code)

    def build(ledgers: list[AccountLedger], interest_code: str, lent_side: str) -> list[LoanAccount]:
        seqs = {r.seq for ledger in ledgers for r in ledger.rows}
        entries = {e.seq: e for e in session.exec(select(JournalEntry).where(
            JournalEntry.group_id == group_id, JournalEntry.seq.in_(seqs))).all()} if seqs else {}  # type: ignore[attr-defined]
        interest = _interest_by_entry(session, group_id, interest_code, [e.id for e in entries.values()])
        out = []
        for ledger in ledgers:
            if not ledger.rows and not ledger.opening:
                continue
            rows = []
            for r in ledger.rows:
                lent, repaid = (r.debit, r.credit) if lent_side == "debit" else (r.credit, r.debit)
                entry = entries.get(r.seq)
                own = entry is not None and (ledger.member_id is None or entry.member_id == ledger.member_id)
                rows.append(LoanRow(r.day, r.seq, r.kind, lent, repaid,
                                    interest.get(entry.id, 0) if own and repaid else 0, r.balance))
            out.append(LoanAccount(ledger.code, ledger.name, ledger.member_id, ledger.opening, rows, ledger.closing))
        return out

    return LoanLedger(start, end,
                      build(account_ledgers(session, group_id, loans, start, end, tz), INTEREST, "debit"),
                      build(account_ledgers(session, group_id, borrowed, start, end, tz), INTEREST_PAID, "credit"))


def general_ledger(session: Session, group_id: str, start: date, end: date, account: str | None = None,
                   tz: str = INDIA_TZ) -> list[AccountLedger]:
    """`general_ledger`: every account with an opening balance or a movement in the range (or one
    account, by code), in code order."""
    accounts = accounts_by_code(session, group_id)
    if account is not None and account not in accounts:
        fail("unknown_account", "ledger_unknown_account", 404)
    chosen = [accounts[account]] if account else sorted(accounts.values(), key=lambda a: a.code)
    return [ledger for ledger in account_ledgers(session, group_id, chosen, start, end, tz)
            if account or ledger.rows or ledger.opening]


__all__ = ["cash_book", "bank_book", "loan_ledger", "general_ledger", "account_ledgers", "LIQUID_HEADS"]
