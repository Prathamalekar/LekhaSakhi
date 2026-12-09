"""`import_statement`: the bank's statement file becomes statement rows; Account Aggregator data later.

Today the file is the CSV a bank's net banking gives (or one a spreadsheet saves). Banks name
their columns differently, so the header row is found by its names: a date (Txn Date, Value Date),
words (Description, Narration, Particulars), a reference or cheque number, money out (Debit,
Withdrawal), money in (Credit, Deposit), or one amount with a Dr/Cr column, and the balance.
Lines before the header (the bank's own title rows) are skipped. Paise are rounded half up to
whole rupees, and the row says so.

The same row imported twice (a second download, an overlapping month) is stored once: each row
has a fingerprint of its account, date, direction, amount, balance, reference and words, and of
how many identical rows came before it in the same file.

Account Aggregator data comes only through a licensed partner, later; nothing here calls one.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from datetime import date

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.hashing import sha256_hex
from ..registry.models import BankAccount
from .models import BankStatementLine
from .passbook_scan import OPEN, ParsedRow, parse_date, parse_paise, to_rupees

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
_COLUMNS = {
    "date": ("txn date", "transaction date", "tran date", "date", "value date", "posting date", "दिनांक",
             "तारीख"),
    "narration": ("description", "narration", "particulars", "remarks", "details", "transaction details",
                  "विवरण"),
    "reference": ("ref no", "reference", "reference no", "chq/ref no", "ref no./cheque no.", "utr", "utr no",
                  "transaction id"),
    "cheque": ("cheque no", "chq no", "cheque number", "instrument no"),
    "out": ("debit", "withdrawal", "withdrawal amt", "withdrawals", "debit amount", "dr amount", "निकासी"),
    "in": ("credit", "deposit", "deposit amt", "deposits", "credit amount", "cr amount", "जमा"),
    "amount": ("amount", "transaction amount", "राशि"),
    "type": ("dr/cr", "cr/dr", "type", "debit/credit"),
    "balance": ("balance", "closing balance", "available balance", "running balance", "शेष"),
}


def _name(cell: str) -> str:
    return " ".join(re.sub(r"[()₹]|\(inr\)|\(rs\.?\)", " ", cell.lower()).replace("rs.", " ").split()).strip(" .:")


def _header(row: list[str]) -> dict[str, int] | None:
    names = [_name(c) for c in row]
    found: dict[str, int] = {}
    for field, choices in _COLUMNS.items():
        for choice in map(_name, choices):     # the first name in the list wins (Txn Date before Value Date)
            if choice in names and names.index(choice) not in found.values():
                found[field] = names.index(choice)
                break
    money = ("in" in found and "out" in found) or ("amount" in found and "type" in found)
    return found if "date" in found and money else None


def _cell(row: list[str], columns: dict[str, int], field: str) -> str:
    i = columns.get(field)
    return row[i].strip() if i is not None and i < len(row) else ""


def _row(row: list[str], columns: dict[str, int]) -> ParsedRow | None:
    when = parse_date(_cell(row, columns, "date"))
    if when is None:
        return None                            # a total, a blank or a footer line
    if "in" in columns:
        money_in, money_out = parse_paise(_cell(row, columns, "in")), parse_paise(_cell(row, columns, "out"))
    else:
        amount, kind = parse_paise(_cell(row, columns, "amount")), _cell(row, columns, "type").lower()
        is_in = kind.startswith(("cr", "c", "जमा"))
        money_in, money_out = (amount, None) if is_in else (None, amount)
    money_in, money_out = money_in or 0, money_out or 0
    if (money_in > 0) == (money_out > 0):
        return None
    paise = money_in or money_out
    balance_text = _cell(row, columns, "balance")
    balance = parse_paise(balance_text) if balance_text else None
    if balance is not None and re.search(r"dr\.?$", balance_text, re.IGNORECASE):
        balance = -balance                     # an overdrawn (cash credit) account
    amount, rounded = to_rupees(paise)
    balance_rupees, balance_rounded = to_rupees(balance) if balance is not None else (None, False)
    reference, cheque = _cell(row, columns, "reference")[:40], _cell(row, columns, "cheque")[:20]
    if not cheque and re.fullmatch(r"\d{6}", reference):
        cheque = reference                     # one "Ref No./Cheque No." column holding a cheque number
    return ParsedRow(when, " ".join(_cell(row, columns, "narration").split())[:200], reference, cheque,
                     "in" if money_in else "out", amount, balance_rupees, rounded or balance_rounded)


def parse_statement_csv(data: bytes) -> list[ParsedRow]:
    """The rows of a bank's CSV statement, oldest first as the file has them."""
    if len(data) > MAX_FILE_BYTES:
        fail("file_size", "bank_file_size", 413)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    columns: dict[str, int] | None = None
    rows: list[ParsedRow] = []
    try:
        for cells in csv.reader(io.StringIO(text)):
            if columns is None:
                columns = _header(cells)
                continue
            parsed = _row(cells, columns)
            if parsed is not None:
                rows.append(parsed)
            if len(rows) > MAX_ROWS:
                fail("file_size", "bank_file_size", 413)
    except (csv.Error, ValueError):
        fail("file_unreadable", "bank_file_unreadable", 422)
    if columns is None:
        fail("file_unreadable", "bank_file_unreadable", 422)
    return rows


def fingerprint(account_id: str, row: ParsedRow, nth: int) -> str:
    parts = (account_id, row.value_date.isoformat(), row.direction, str(row.amount), str(row.balance),
             row.reference, row.cheque_no, " ".join(row.narration.lower().split()), str(nth))
    return sha256_hex("|".join(parts).encode("utf-8"))


def store_rows(session: Session, account: BankAccount, rows: list[ParsedRow], *, source: str, status: str,
               created_by: str) -> tuple[list[BankStatementLine], int]:
    """Store the rows not already known for this account. Returns the new rows and how many were known."""
    known = set(session.exec(select(BankStatementLine.fingerprint)
                             .where(BankStatementLine.bank_account_id == account.id)).all())
    seen: Counter[tuple] = Counter()
    added: list[BankStatementLine] = []
    skipped = 0
    for row in rows:
        same = (row.value_date, row.direction, row.amount, row.balance, row.reference, row.cheque_no, row.narration)
        mark = fingerprint(account.id, row, seen[same])
        seen[same] += 1
        if mark in known:
            skipped += 1
            continue
        known.add(mark)
        line = BankStatementLine(group_id=account.group_id, bank_account_id=account.id, source=source,
                                 value_date=row.value_date, narration=row.narration, reference=row.reference,
                                 cheque_no=row.cheque_no, direction=row.direction, amount=row.amount,
                                 balance=row.balance, paise_rounded=row.paise_rounded, fingerprint=mark,
                                 status=status, created_by=created_by)
        session.add(line)
        added.append(line)
    session.flush()
    return added, skipped


def import_statement(session: Session, account: BankAccount, data: bytes, *, created_by: str,
                     today: date) -> tuple[list[BankStatementLine], int]:
    """`import_statement`: a statement file's rows, stored once each, ready to reconcile."""
    rows = parse_statement_csv(data)
    if any(r.value_date > today for r in rows):
        fail("future_date", "bank_tx_future", 422)
    return store_rows(session, account, rows, source="statement", status=OPEN, created_by=created_by)


def lines_of(session: Session, account: BankAccount, status: str | None = None) -> list[BankStatementLine]:
    query = select(BankStatementLine).where(BankStatementLine.bank_account_id == account.id)
    if status:
        query = query.where(BankStatementLine.status == status)
    return list(session.exec(query.order_by(BankStatementLine.value_date, BankStatementLine.id)).all())
