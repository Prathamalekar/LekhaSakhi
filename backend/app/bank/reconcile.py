"""`reconcile` and `check_balance`: the bank's rows against the books, and the bank's balance
against the books' balance. What does not match becomes a task for the treasurer.

Matching, for one account, up to the period's last day:
1. Rows already matched stay matched (each journal entry matches one row of an account).
2. The same cheque number or bank reference, the same direction and the same amount.
3. Otherwise the same direction and amount within 7 days, the nearest date first.
A row of the bank that the books do not have opens a task (kind `unmatched_line`); the task
closes by itself when a later reconcile matches the row, or when a UPI payment it was is heard.
A row held for a UPI payment waiting for her "haan" is listed but is not a task. An entry of the books the bank does not
show yet (a cheque not presented, a deposit not credited) is listed, not a task: it is in transit.

The reconciliation statement, as LokOS's bank reconciliation, at the period's end:

      balance in the books
    + cheques issued, not yet presented          (books: money out, the bank has not paid it)
    - deposits made, not yet credited            (books: money in, the bank has not shown it)
    + credits the bank shows, not in the books   (interest, a UPI payment not yet heard)
    - debits the bank shows, not in the books    (charges not yet recorded)
    = balance the bank should show; less the bank's own balance is the difference left

Book entries dated more than 7 days before the account's first bank row are before the
statement starts and are not compared; an opening balance shows as the difference left.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.time import now
from ..ledger.accounts import accounts_by_code
from ..ledger.dates import INDIA_TZ, entry_day
from ..ledger.models import JournalEntry, Posting
from ..models import Meeting
from ..registry.models import BankAccount
from .models import BankStatementLine, BankTask, BankTransaction
from .passbook_scan import HELD, OPEN
from .transactions import book_balance, book_codes

MATCHED = "matched"
WINDOW = timedelta(days=7)
UNMATCHED_LINE, BALANCE_DIFFERENCE = "unmatched_line", "balance_difference"
TASK_OPEN, TASK_DONE = "open", "done"


@dataclass(frozen=True)
class BookItem:
    entry_id: str
    value_date: date
    direction: str          # in | out, for the bank account
    amount: int
    narration: str
    reference: str = ""
    cheque_no: str = ""


@dataclass(frozen=True)
class Item:
    """One row in a list: a bank row (`line_id`) or a book entry (`entry_id`)."""
    value_date: date
    direction: str
    amount: int
    narration: str
    line_id: str | None = None
    entry_id: str | None = None
    reference: str = ""
    cheque_no: str = ""
    cheque_type: str = ""   # issued | deposited, when a cheque number is known
    cheque_status: str = "" # cleared | not cleared
    task_id: str | None = None


@dataclass
class Reconciliation:
    account_id: str
    start: date
    end: date
    matched: list[Item] = field(default_factory=list)          # bank rows of the period that matched
    unmatched_bank: list[Item] = field(default_factory=list)   # bank rows the books do not have (tasks)
    unmatched_books: list[Item] = field(default_factory=list)  # book entries the bank does not show yet
    book_balance: int = 0
    bank_balance: int | None = None
    issued_not_presented: int = 0
    deposited_not_credited: int = 0
    bank_credits_not_in_books: int = 0
    bank_debits_not_in_books: int = 0
    adjusted_balance: int = 0
    difference: int | None = None
    tasks_opened: int = 0

    @property
    def statement_rows(self) -> int:
        return len(self.matched) + sum(1 for i in self.unmatched_bank if self.start <= i.value_date <= self.end)


# ---- The treasurer's tasks -----------------------------------------------------------------------

def treasurer_of(session: Session, group_id: str) -> str | None:
    from ..identity.roles import signers

    found = signers(session, group_id, ("treasurer",))
    return found[0].person_id if found else None


def _open_task(session: Session, account: BankAccount, kind: str, *, on: date, line_id: str | None = None,
               difference: int = 0) -> tuple[BankTask, bool]:
    query = select(BankTask).where(BankTask.bank_account_id == account.id, BankTask.kind == kind,
                                   BankTask.status == TASK_OPEN)
    query = query.where(BankTask.statement_line_id == line_id) if line_id else query
    task = session.exec(query).first()
    if task is not None:
        if kind == BALANCE_DIFFERENCE:
            task.difference, task.raised_on = difference, on
            session.add(task)
        return task, False
    task = BankTask(group_id=account.group_id, bank_account_id=account.id, kind=kind, statement_line_id=line_id,
                    difference=difference, raised_on=on, assigned_to=treasurer_of(session, account.group_id))
    session.add(task)
    session.flush()
    return task, True


def close_tasks_for_line(session: Session, line: BankStatementLine, *, by: str | None, note: str) -> None:
    for task in session.exec(select(BankTask).where(BankTask.statement_line_id == line.id,
                                                    BankTask.status == TASK_OPEN)).all():
        task.status, task.done_at, task.done_by, task.note = TASK_DONE, now(), by, note
        session.add(task)


def tasks_of(session: Session, group_id: str, status: str | None = TASK_OPEN) -> list[BankTask]:
    query = select(BankTask).where(BankTask.group_id == group_id)
    if status:
        query = query.where(BankTask.status == status)
    return list(session.exec(query.order_by(BankTask.id)).all())


def finish_task(session: Session, task: BankTask, *, done_by: str, note: str) -> BankTask:
    """The treasurer looked into it: what she found, in her words."""
    if task.status != TASK_OPEN:
        fail("task_done", "bank_task_done", 409)
    clean = " ".join((note or "").split())[:300]
    if not clean:
        fail("note_needed", "bank_task_note", 422)
    task.status, task.done_at, task.done_by, task.note = TASK_DONE, now(), done_by, clean
    session.add(task)
    session.flush()
    return task


# ---- The books' side ----------------------------------------------------------------------------

def book_items(session: Session, account: BankAccount, end: date, tz: str = INDIA_TZ) -> list[BookItem]:
    """Every entry that moved this account's money in the books, by the day the money moved,
    leaving out an entry and its reversal (together they never happened)."""
    by_code = accounts_by_code(session, account.group_id)
    ids = [by_code[c].id for c in book_codes(account) if c in by_code]
    if not ids:
        return []
    rows = session.exec(select(JournalEntry, Posting).join(Posting, Posting.entry_id == JournalEntry.id)
                        .where(JournalEntry.group_id == account.group_id,
                               Posting.account_id.in_(ids))  # type: ignore[attr-defined]
                        .order_by(JournalEntry.seq, Posting.line)).all()
    net: dict[str, int] = {}
    entries: dict[str, JournalEntry] = {}
    for entry, posting in rows:
        net[entry.id] = net.get(entry.id, 0) + posting.debit - posting.credit
        entries[entry.id] = entry
    undone = {e.reverses_id for e in entries.values() if e.reverses_id}
    undone |= {e.id for e in entries.values() if e.reverses_id}
    bank_rows = {t.entry_id: t for t in session.exec(
        select(BankTransaction).where(BankTransaction.group_id == account.group_id,
                                      BankTransaction.entry_id.in_(list(entries)))).all()}  # type: ignore[union-attr]
    meetings = {m.id: m.date for m in session.exec(select(Meeting).where(
        Meeting.id.in_({e.meeting_id for e in entries.values() if e.meeting_id}))).all()}  # type: ignore[attr-defined]
    items = []
    for entry_id, amount in net.items():
        entry = entries[entry_id]
        if amount == 0 or entry_id in undone:
            continue
        bank_row = bank_rows.get(entry_id)
        day = bank_row.value_date if bank_row else \
            meetings.get(entry.meeting_id or "") or entry_day(entry.created_at, tz)
        if day > end:
            continue
        items.append(BookItem(entry_id, day, "in" if amount > 0 else "out", abs(amount), entry.narration,
                              bank_row.reference if bank_row else "", bank_row.cheque_no if bank_row else ""))
    return sorted(items, key=lambda i: (i.value_date, i.entry_id))


# ---- Matching ------------------------------------------------------------------------------------

def _same(line: BankStatementLine, item: BookItem) -> bool:
    return line.direction == item.direction and line.amount == item.amount


def _by_reference(line: BankStatementLine, item: BookItem) -> bool:
    return _same(line, item) and bool(
        (line.cheque_no and line.cheque_no.lstrip("0") == item.cheque_no.lstrip("0") and item.cheque_no) or
        (line.reference and item.reference and line.reference.upper() == item.reference.upper()))


def _match(open_lines: list[BankStatementLine], items: list[BookItem]) -> dict[str, BookItem]:
    """Line id -> the book item it matches, by reference first, then by amount and the nearest date."""
    free = list(items)
    found: dict[str, BookItem] = {}
    for line in open_lines:
        item = next((i for i in free if _by_reference(line, i)), None)
        if item is not None:
            found[line.id] = item
            free.remove(item)
    for line in open_lines:
        if line.id in found:
            continue
        near = [i for i in free if _same(line, i) and abs((i.value_date - line.value_date).days) <= WINDOW.days]
        if near:
            item = min(near, key=lambda i: (abs((i.value_date - line.value_date).days), i.value_date, i.entry_id))
            found[line.id] = item
            free.remove(item)
    return found


def _item(line: BankStatementLine | None = None, book: BookItem | None = None, *, cleared: bool = False,
          task_id: str | None = None) -> Item:
    if line is not None:
        cheque = line.cheque_no or (book.cheque_no if book else "")
        return Item(line.value_date, line.direction, line.amount, line.narration, line_id=line.id,
                    entry_id=line.entry_id, reference=line.reference, cheque_no=cheque,
                    cheque_type=("deposited" if line.direction == "in" else "issued") if cheque else "",
                    cheque_status="cleared" if cheque else "", task_id=task_id)
    if book is None:
        raise ValueError("an item is a bank row or a book entry")
    return Item(book.value_date, book.direction, book.amount, book.narration, entry_id=book.entry_id,
                reference=book.reference, cheque_no=book.cheque_no,
                cheque_type=("deposited" if book.direction == "in" else "issued") if book.cheque_no else "",
                cheque_status=("cleared" if cleared else "not cleared") if book.cheque_no else "")


def reconcile(session: Session, account: BankAccount, start: date, end: date, *, by: str | None,
              tz: str = INDIA_TZ) -> Reconciliation:
    """`reconcile`: match the bank's rows to the books up to `end`, open a task for each bank row
    the books do not have, and build the reconciliation statement at `end`."""
    if end < start:
        fail("bad_dates", "ledger_bad_dates", 422)
    lines = list(session.exec(select(BankStatementLine).where(
        BankStatementLine.bank_account_id == account.id,
        BankStatementLine.status.in_((OPEN, HELD, MATCHED)),  # type: ignore[attr-defined]
        BankStatementLine.value_date <= end).order_by(BankStatementLine.value_date, BankStatementLine.id)).all())
    result = Reconciliation(account.id, start, end, book_balance=book_balance(session, account, end))
    first = session.exec(select(BankStatementLine.value_date).where(
        BankStatementLine.bank_account_id == account.id,
        BankStatementLine.status.in_((OPEN, HELD, MATCHED)))  # type: ignore[attr-defined]
        .order_by(BankStatementLine.value_date).limit(1)).first()
    floor = first - WINDOW if first else end + timedelta(days=1)
    items = [i for i in book_items(session, account, end, tz) if i.value_date >= floor]
    by_entry = {i.entry_id: i for i in items}
    taken = {line.entry_id for line in session.exec(select(BankStatementLine).where(
        BankStatementLine.bank_account_id == account.id,
        BankStatementLine.entry_id.is_not(None))).all()}  # type: ignore[union-attr]
    open_lines = [line for line in lines if line.status == OPEN]
    for line_id, item in _match(open_lines, [i for i in items if i.entry_id not in taken]).items():
        line = next(l for l in open_lines if l.id == line_id)
        line.status, line.entry_id, line.matched_at = MATCHED, item.entry_id, now()
        session.add(line)
        close_tasks_for_line(session, line, by=by, note="matched")
        taken.add(item.entry_id)
    session.flush()
    for line in lines:
        if line.status == MATCHED:
            if start <= line.value_date <= end:
                result.matched.append(_item(line, by_entry.get(line.entry_id or "")))
            continue
        task_id = None
        if line.status == OPEN:            # a held row is a UPI payment waiting for her "haan", not a task
            task, new = _open_task(session, account, UNMATCHED_LINE, on=end, line_id=line.id)
            result.tasks_opened += new
            task_id = task.id
        result.unmatched_bank.append(_item(line, task_id=task_id))
        if line.direction == "in":
            result.bank_credits_not_in_books += line.amount
        else:
            result.bank_debits_not_in_books += line.amount
    for item in items:
        if item.entry_id in taken:
            continue
        result.unmatched_books.append(_item(book=item))
        if item.direction == "out":
            result.issued_not_presented += item.amount
        else:
            result.deposited_not_credited += item.amount
    stated = [line for line in lines if line.balance is not None]
    result.bank_balance = stated[-1].balance if stated else None
    result.adjusted_balance = (result.book_balance + result.issued_not_presented - result.deposited_not_credited
                               + result.bank_credits_not_in_books - result.bank_debits_not_in_books)
    if result.bank_balance is not None:
        result.difference = result.bank_balance - result.adjusted_balance
    session.flush()
    return result


# ---- The balance ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class BalanceCheck:
    account_id: str
    on: date
    stated: int
    books: int
    difference: int          # stated less books: positive, the bank shows more
    task_id: str | None


def check_balance(session: Session, account: BankAccount, stated: int, *, on: date) -> BalanceCheck:
    """`check_balance`: the balance the passbook or the bank shows, against the books on that day.
    A difference opens (or updates) a task for the treasurer; no difference closes it."""
    if isinstance(stated, bool) or not isinstance(stated, int):
        fail("not_whole_rupees", "bank_balance_whole", 422)
    books = book_balance(session, account, on)
    difference = stated - books
    task_id = None
    if difference:
        task, _ = _open_task(session, account, BALANCE_DIFFERENCE, on=on, difference=difference)
        task_id = task.id
    else:
        for task in session.exec(select(BankTask).where(BankTask.bank_account_id == account.id,
                                                        BankTask.kind == BALANCE_DIFFERENCE,
                                                        BankTask.status == TASK_OPEN)).all():
            task.status, task.done_at, task.note = TASK_DONE, now(), "balance agrees"
            session.add(task)
    session.flush()
    return BalanceCheck(account.id, on, stated, books, difference, task_id)
