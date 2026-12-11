"""Writing to the books: `post` one balanced entry, `reverse` one. Nothing else writes money.

Rules `post` enforces:
1. Two or more lines; each line is a debit or a credit of whole rupees, never both, never zero.
2. Debits equal credits.
3. Every account belongs to the group and is open.
4. One entry per idempotency key: posting the same key again returns the first entry, and the
   same key with different lines is refused. A retried request never posts twice.
5. Nothing is posted inside a closed period (ledger.periods): not today, if a period somehow ends
   today, and not for a meeting whose date is inside one.
6. The entry gets the group's next number and the previous entry's hash (ledger.chain).
Entries are never changed or deleted (a database trigger refuses it); `reverse` undoes one, and
an entry a seal covers is reversed only with an approval.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import text
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.time import now, today
from .accounts import CASH, EARNINGS, FINE, INTEREST, ensure_accounts, loan_code, savings_code
from .chain import GENESIS, entry_hash
from .engine import DEPOSIT, FINE as FINE_ROW, INTEREST as INTEREST_ROW, LOAN, PRINCIPAL, SAVINGS, WITHDRAWAL, Entry
from .models import JournalEntry, Period, Posting

OPENING, TURN, REVERSAL, ADJUSTMENT = "opening", "turn", "reversal", "adjustment"
CLOSING, DIVIDEND, SETTLEMENT = "closing", "dividend", "settlement"


@dataclass(frozen=True)
class Line:
    account: str      # the account's code
    debit: int = 0
    credit: int = 0

    def __post_init__(self) -> None:
        rupees(self.debit, "debit")
        rupees(self.credit, "credit")
        if (self.debit == 0) == (self.credit == 0):
            raise ValueError("a line is a debit or a credit, not both and not neither")

    def flipped(self) -> "Line":
        return Line(self.account, debit=self.credit, credit=self.debit)


def debit(account: str, amount: int) -> Line:
    return Line(account, debit=amount)


def credit(account: str, amount: int) -> Line:
    return Line(account, credit=amount)


def _lock(session: Session, group_id: str) -> None:
    """One writer per group at a time, so entry numbers and hashes never fork."""
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"ledger:{group_id}"})


def closed_until(session: Session, group_id: str):
    """The last date of the group's latest closed period, or None."""
    row = session.exec(select(Period).where(Period.group_id == group_id)
                       .order_by(Period.end.desc()).limit(1)).first()  # type: ignore[attr-defined]
    return row.end if row else None


def _not_closed(session: Session, group_id: str, meeting_id: str | None) -> None:
    until = closed_until(session, group_id)
    if until is None:
        return
    if today() <= until:
        fail("period_closed", "ledger_closed_period", 409)
    if meeting_id is not None:
        from ..models import Meeting
        meeting = session.get(Meeting, meeting_id)
        if meeting is not None and meeting.date <= until:
            fail("period_closed", "ledger_closed_period", 409)


def entry_lines(session: Session, entry: JournalEntry) -> list[Line]:
    from .models import Account
    rows = session.exec(select(Posting, Account).where(Posting.entry_id == entry.id, Posting.account_id == Account.id)
                        .order_by(Posting.line)).all()
    return [Line(account.code, p.debit, p.credit) for p, account in rows]


def post(session: Session, group_id: str, lines: Iterable[Line], *, key: str, kind: str, created_by: str,
         narration: str = "", meeting_id: str | None = None, member_id: str | None = None,
         proposal_id: str | None = None, reverses_id: str | None = None) -> JournalEntry:
    """Write one balanced journal entry and extend the group's hash chain."""
    lines = [line for line in lines]
    if len(lines) < 2:
        raise ValueError("an entry needs at least two lines")
    if sum(line.debit for line in lines) != sum(line.credit for line in lines):
        raise ValueError("debits must equal credits")
    _lock(session, group_id)
    existing = session.exec(select(JournalEntry).where(JournalEntry.group_id == group_id,
                                                       JournalEntry.idempotency_key == key)).first()
    if existing is not None:
        if entry_lines(session, existing) != lines:
            fail("already_posted", "ledger_already_posted", 409)
        return existing
    _not_closed(session, group_id, meeting_id)
    accounts = ensure_accounts(session, group_id, [line.account for line in lines])
    for line in lines:
        account = accounts.get(line.account)
        if account is None or account.closed_at is not None:
            raise ValueError(f"no open account {line.account!r} in this group")
    last = session.exec(select(JournalEntry).where(JournalEntry.group_id == group_id)
                        .order_by(JournalEntry.seq.desc()).limit(1)).first()  # type: ignore[attr-defined]
    seq, prev_hash = (last.seq + 1, last.hash) if last else (1, GENESIS)
    created_at = now()
    entry = JournalEntry(group_id=group_id, seq=seq, idempotency_key=key, kind=kind, narration=narration,
                         meeting_id=meeting_id, member_id=member_id, proposal_id=proposal_id,
                         reverses_id=reverses_id, created_by=created_by, created_at=created_at,
                         prev_hash=prev_hash, hash="")
    entry.hash = entry_hash(group_id=group_id, seq=seq, idempotency_key=key, kind=kind, narration=narration,
                            meeting_id=meeting_id, member_id=member_id, proposal_id=proposal_id,
                            reverses_id=reverses_id, created_by=created_by, created_at=created_at,
                            prev_hash=prev_hash, lines=[(l.account, l.debit, l.credit) for l in lines])
    session.add(entry)
    session.flush()
    for number, line in enumerate(lines, start=1):
        session.add(Posting(entry_id=entry.id, line=number, account_id=accounts[line.account].id,
                            debit=line.debit, credit=line.credit))
    session.flush()
    return entry


def reverse(session: Session, entry_id: str, *, reason: str, created_by: str,
            proposal_id: str | None = None) -> JournalEntry:
    """`reverse`: undo an entry with its mirror image. The original stays; an entry is reversed only
    once; an entry a seal covers needs the approval that allowed it (`proposal_id`)."""
    from .seals import last_seal, payload_of

    original = session.get(JournalEntry, entry_id)
    if original is None:
        raise api_error("unknown_entry", "ledger_unknown_entry", 404)
    if original.kind == REVERSAL:
        fail("cannot_reverse", "ledger_cannot_reverse", 409)
    seal = last_seal(session, original.group_id)
    if proposal_id is None and seal is not None and original.seq <= payload_of(seal)["last_entry_seq"]:
        fail("needs_approval", "ledger_reverse_needs_approval", 409)
    return post(session, original.group_id, [line.flipped() for line in entry_lines(session, original)],
                key=f"reverse:{original.id}", kind=REVERSAL, created_by=created_by, narration=reason,
                meeting_id=original.meeting_id, member_id=original.member_id, proposal_id=proposal_id,
                reverses_id=original.id)


# ---- The entries today's meeting makes ---------------------------------------------------------

def turn_lines(member_id: str, entries: Iterable[Entry]) -> list[Line]:
    """Her confirmed turn: the cash she handed over, credited to her savings, her loan, interest and fines."""
    credits = []
    for e in entries:
        account = {SAVINGS: savings_code(member_id), INTEREST_ROW: INTEREST, PRINCIPAL: loan_code(member_id),
                   FINE_ROW: FINE}[e.type]
        credits.append(credit(account, e.amount))
    return [debit(CASH, sum(c.credit for c in credits)), *credits]


def fund_action_lines(kind: str, member_id: str, amount: int, savings_type: str = "compulsory") -> list[Line]:
    """A loan paid out, savings handed back (from one type of her savings), or savings added outside a turn."""
    if kind == LOAN:
        return [debit(loan_code(member_id), amount), credit(CASH, amount)]
    if kind == WITHDRAWAL:
        return [debit(savings_code(member_id, savings_type), amount), credit(CASH, amount)]
    if kind == DEPOSIT:
        return [debit(CASH, amount), credit(savings_code(member_id), amount)]
    raise ValueError(f"unknown fund action {kind!r}")


def member_opening_lines(member_id: str, savings: int | dict[str, int], loan: int) -> list[Line]:
    """Her balances from before the app: savings the group owes her (one amount, compulsory; or by
    type, such as {"compulsory": 2400, "voluntary": 300, "health_savings": 120}), a loan she owes
    the group. The difference is cash the group already holds (or, for a loan larger than her
    savings, gave out)."""
    by_type = savings if isinstance(savings, dict) else {"compulsory": savings}
    savings = sum(by_type.values())
    lines = []
    if loan:
        lines.append(debit(loan_code(member_id), loan))
    for savings_type, amount in sorted(by_type.items()):
        if amount:
            lines.append(credit(savings_code(member_id, savings_type), amount))
    if savings > loan:
        lines.insert(0, debit(CASH, savings - loan))
    elif loan > savings:
        lines.append(credit(CASH, loan - savings))
    return lines


def earnings_lines(change: int) -> list[Line]:
    """Earnings from before the app (interest and fines), as cash the group holds."""
    if change > 0:
        return [debit(CASH, change), credit(EARNINGS, change)]
    return [debit(EARNINGS, -change), credit(CASH, -change)]
