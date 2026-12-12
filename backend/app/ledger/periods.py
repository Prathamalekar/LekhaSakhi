"""`close_period`: lock a month or a financial year (April to March).

A period closes only after it has ended, only once, and only when every meeting held in it is
sealed. Closing keeps the books' head and the four statements as they stood, with their hash;
after that `post` refuses anything that would fall inside it. Closing a year also moves the year's
income less expenses into "surplus carried forward" (one closing entry), which is what the
share-out divides; years close in order, so no year's surplus is carried twice.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date

from sqlmodel import Session, select

from ..core.errors import fail
from ..core.hashing import canonical_json, sha256_hex
from ..core.time import INDIA_TZ, today as today_in
from .accounts import SURPLUS
from .dates import day_start, financial_year_end, financial_year_start, month_end
from .models import JournalEntry, Period
from .positions import trial_balance
from .postings import CLOSING, credit, debit, post
from .seals import chain_head
from .statements import balance_sheet, income_and_expenditure, receipts_and_payments

MONTH, YEAR = "month", "year"


def period_end(kind: str, start: date) -> date:
    if kind == MONTH and start.day == 1:
        return month_end(start)
    if kind == YEAR and start == financial_year_start(start) and start.day == 1:
        return financial_year_end(start)
    fail("bad_period", "ledger_period_start", 422)


def periods_of(session: Session, group_id: str) -> list[Period]:
    return list(session.exec(select(Period).where(Period.group_id == group_id)
                             .order_by(Period.start, Period.kind)).all())


def statements_of(session: Session, group_id: str, start: date, end: date, tz: str = INDIA_TZ) -> dict:
    """The four statements for a period, as plain data (what a closed period keeps)."""
    tb = trial_balance(session, group_id, end)
    return {"trial_balance": {"rows": [list(r) for r in tb.rows], "total_debit": tb.total_debit,
                              "total_credit": tb.total_credit},
            "receipts_and_payments": asdict(receipts_and_payments(session, group_id, start, end, tz)),
            "income_and_expenditure": asdict(income_and_expenditure(session, group_id, start, end, tz)),
            "balance_sheet": asdict(balance_sheet(session, group_id, end, tz))}


def _year_closing_lines(session: Session, group_id: str, start: date, end: date, tz: str):
    """The year's income and expenses, each taken to zero against surplus carried forward."""
    ie = income_and_expenditure(session, group_id, start, end, tz)
    lines = [debit(i.label, i.amount) if i.amount > 0 else credit(i.label, -i.amount) for i in ie.income]
    lines += [credit(e.label, e.amount) if e.amount > 0 else debit(e.label, -e.amount) for e in ie.expenditure]
    if ie.surplus > 0:
        lines.append(credit(SURPLUS, ie.surplus))
    elif ie.surplus < 0:
        lines.append(debit(SURPLUS, -ie.surplus))
    return lines


def close_period(session: Session, group_id: str, kind: str, start: date, *, closed_by: str,
                 today: date | None = None, tz: str = INDIA_TZ) -> Period:
    """`close_period`: lock the period and keep its statements. Refused while it is still running,
    if it is already closed, or if a meeting held in it is not sealed."""
    from ..meetings.lifecycle import unsealed_between

    end = period_end(kind, start)
    if end >= (today or today_in(tz)):
        fail("period_not_over", "ledger_period_not_over", 409)
    if session.exec(select(Period).where(Period.group_id == group_id, Period.kind == kind,
                                         Period.start == start)).first() is not None:
        fail("period_closed", "ledger_period_already_closed", 409)
    if unsealed_between(session, group_id, start, end):
        fail("period_unsealed", "ledger_period_unsealed", 409)
    closing_entry_id = None
    if kind == YEAR:
        earlier = session.exec(select(JournalEntry.id).where(
            JournalEntry.group_id == group_id, JournalEntry.created_at < day_start(start, tz)).limit(1)).first()
        previous = financial_year_start(start.replace(year=start.year - 1))
        if earlier is not None and session.exec(select(Period).where(
                Period.group_id == group_id, Period.kind == YEAR, Period.start == previous)).first() is None:
            fail("close_previous_year", "ledger_close_previous_year", 409)
    statements = statements_of(session, group_id, start, end, tz)
    if kind == YEAR:
        lines = _year_closing_lines(session, group_id, start, end, tz)
        if len(lines) >= 2:
            entry = post(session, group_id, lines, key=f"close:year:{start.isoformat()}", kind=CLOSING,
                         created_by=closed_by, narration=f"Year {start.year}-{start.year + 1}: surplus carried forward")
            closing_entry_id = entry.id
    seq, head = chain_head(session, group_id)
    blob = canonical_json(json.loads(json.dumps(statements, default=str)))
    period = Period(group_id=group_id, kind=kind, start=start, end=end, last_entry_seq=seq, last_entry_hash=head,
                    statements=blob.decode("utf-8"), statements_hash=sha256_hex(blob),
                    closing_entry_id=closing_entry_id, closed_by=closed_by)
    session.add(period)
    session.flush()
    return period
