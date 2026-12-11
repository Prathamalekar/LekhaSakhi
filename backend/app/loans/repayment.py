"""What each loan has been paid, what is owed now, and what is late, worked out from the books.

The journal is the only record of money (ledger). A member's turn posts interest to
income:interest and principal to loan:<member>; this module replays her entries in order and
places each payment on her loans' instalments, so it can always be rebuilt:

1. Interest pays the unpaid interest of instalments already due, oldest first (overdue first).
2. Principal pays the unpaid principal of instalments already due, oldest first; then principal
   from before the app (her opening balance, "legacy"); then the next instalments ahead.
3. A loan whose principal is all paid owes no interest on instalments that fall due later: it is
   cleared, and closes (`close_loan`) once nothing due is unpaid.
4. A reversed entry and its reversal are left out together. A write-off clears its own loan; a
   loan whose payment out was reversed (a correction) counts for nothing.

What is owed at a meeting (`owed_now`) keeps the same order for the turn's split
(ledger.engine.split_repayment): each overdue instalment's interest then principal, then the
interest due today (with interest on any legacy principal, at the bylaws' rate), then the
principal due today. Anything more is paid ahead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..ledger.accounts import INTEREST, loan_code
from ..ledger.dates import entry_day
from ..ledger.engine import RepaymentSplit, interest_due, split_owed
from ..ledger.models import Account, JournalEntry, Posting
from .models import Loan, LoanInstalment, LoanSchedule
from .schedule import bucket

ACTIVE, CLOSED, WRITTEN_OFF, REVERSED = "active", "closed", "written_off", "reversed"
INT, PRIN = "interest", "principal"


@dataclass
class Slot:
    """One instalment and what has been paid on it."""
    loan_id: str
    order: int
    number: int
    due_on: date
    principal: int
    interest: int
    paid_principal: int = 0
    paid_interest: int = 0

    @property
    def unpaid_principal(self) -> int:
        return self.principal - self.paid_principal

    @property
    def unpaid_interest(self) -> int:
        return self.interest - self.paid_interest

    @property
    def unpaid(self) -> int:
        return self.unpaid_principal + self.unpaid_interest


@dataclass
class LoanState:
    loan: Loan
    order: int
    schedule: LoanSchedule | None = None
    slots: list[Slot] = field(default_factory=list)
    written_off: bool = False
    reversed: bool = False              # its disbursement entry was reversed
    cleared_on: date | None = None      # the day its principal was all paid

    @property
    def outstanding(self) -> int:
        if self.written_off or self.reversed or self.schedule is None:
            return 0
        return self.schedule.principal - sum(s.paid_principal for s in self.slots)

    def live_slots(self) -> list[Slot]:
        """Instalments still counting: none after a write-off, none falling due after it was cleared."""
        if self.written_off or self.reversed:
            return []
        return [s for s in self.slots if self.cleared_on is None or s.due_on <= self.cleared_on]

    def due_by(self, day: date) -> list[Slot]:
        return [s for s in self.live_slots() if s.due_on <= day and s.unpaid]


@dataclass
class MemberLoans:
    loans: list[LoanState]
    legacy: int = 0                    # principal from before schedules (opening balance), still owed
    unplaced: int = 0                  # principal paid beyond every loan: should stay 0

    def by_id(self, loan_id: str) -> LoanState:
        for state in self.loans:
            if state.loan.id == loan_id:
                return state
        fail("unknown_loan", "loan_unknown", 404)

    @property
    def outstanding(self) -> int:
        return self.legacy + sum(s.outstanding for s in self.loans)


def _slots(schedule: LoanSchedule, rows: Iterable[LoanInstalment], order: int) -> list[Slot]:
    return [Slot(schedule.loan_id, order, r.number, r.due_on, r.principal, r.interest)
            for r in sorted(rows, key=lambda r: r.number)]


def _allocate(states: list[LoanState], legacy: list[int], day: date, interest: int, principal: int) -> int:
    """Place one payment. Returns principal that found no loan."""
    due = sorted((s for st in states for s in st.live_slots() if s.due_on <= day),
                 key=lambda s: (s.due_on, s.order, s.number))
    for s in due:
        take = min(interest, s.unpaid_interest)
        s.paid_interest, interest = s.paid_interest + take, interest - take
    for s in due:
        take = min(principal, s.unpaid_principal)
        s.paid_principal, principal = s.paid_principal + take, principal - take
    take = min(principal, legacy[0])
    legacy[0], principal = legacy[0] - take, principal - take
    ahead = sorted((s for st in states for s in st.live_slots() if s.due_on > day), key=lambda s: (s.order, s.number))
    for s in ahead:
        take = min(principal, s.unpaid_principal)
        s.paid_principal, principal = s.paid_principal + take, principal - take
    for st in states:
        if st.schedule is not None and st.cleared_on is None and st.live_slots() and st.outstanding == 0:
            st.cleared_on = day
    return principal


def member_loans(session: Session, group_id: str, member_id: str, until: date | None = None) -> MemberLoans:
    """Her loans as they stand after every entry (to the end of `until`, if given)."""
    loans = list(session.exec(select(Loan).where(Loan.group_id == group_id, Loan.member_id == member_id)
                              .order_by(Loan.created_at, Loan.id)).all())
    states = [LoanState(loan, i) for i, loan in enumerate(loans)]
    by_loan = {s.loan.id: s for s in states}
    schedules = list(session.exec(select(LoanSchedule).where(
        LoanSchedule.loan_id.in_(list(by_loan)))).all()) if loans else []  # type: ignore[attr-defined]
    instalments: dict[str, list[LoanInstalment]] = {}
    if schedules:
        for row in session.exec(select(LoanInstalment).where(
                LoanInstalment.schedule_id.in_([s.id for s in schedules]))).all():  # type: ignore[attr-defined]
            instalments.setdefault(row.schedule_id, []).append(row)
    pending = sorted(schedules, key=lambda s: (s.after_seq, s.version))
    disbursed = {loan.entry_id for loan in loans}
    written = {loan.write_off_entry_id: loan.id for loan in loans if loan.write_off_entry_id}

    code = loan_code(member_id)
    rows = session.exec(
        select(JournalEntry, Posting, Account)
        .join(Posting, Posting.entry_id == JournalEntry.id, isouter=True)
        .join(Account, Account.id == Posting.account_id, isouter=True)
        .where(JournalEntry.group_id == group_id, JournalEntry.member_id == member_id)
        .order_by(JournalEntry.seq, Posting.line)).all()
    entries: dict[str, JournalEntry] = {}
    lines: dict[str, list[tuple[str, int, int]]] = {}
    for entry, posting, account in rows:
        entries[entry.id] = entry
        if posting is not None and account is not None and account.code in (code, INTEREST):
            lines.setdefault(entry.id, []).append((account.code, posting.debit, posting.credit))
    undone = {e.reverses_id for e in entries.values() if e.reverses_id} | \
             {e.id for e in entries.values() if e.reverses_id}

    for state in states:
        state.reversed = state.loan.entry_id in undone
    legacy, unplaced, last_seq = [0], 0, 0

    def start_schedules(before_seq: int | None) -> None:
        while pending and (before_seq is None or pending[0].after_seq < before_seq):
            schedule = pending.pop(0)
            state = by_loan[schedule.loan_id]
            state.schedule, state.cleared_on = schedule, None
            state.slots = _slots(schedule, instalments.get(schedule.id, []), state.order)

    for entry in sorted(entries.values(), key=lambda e: e.seq):
        day = entry_day(entry.created_at)
        if until is not None and day > until:
            break
        start_schedules(entry.seq)
        last_seq = entry.seq
        if entry.id in undone or entry.id in disbursed:
            continue
        if entry.id in written:
            by_loan[written[entry.id]].written_off = True
            continue
        mine = lines.get(entry.id, [])
        loan_debit = sum(d for c, d, _ in mine if c == code)
        paid_principal = sum(cr for c, _, cr in mine if c == code)
        paid_interest = max(sum(cr - d for c, d, cr in mine if c == INTEREST), 0)
        legacy[0] += loan_debit
        if paid_principal or paid_interest:
            unplaced += _allocate(states, legacy, day, paid_interest, paid_principal)
    start_schedules(None if until is None else last_seq + 1)
    return MemberLoans(states, legacy[0], unplaced)


# ---- What is owed ------------------------------------------------------------------------------

def owed_now(session: Session, group_id: str, member_id: str, day: date, *, rate_percent: int,
             meetings_per_month: int) -> tuple[tuple[str, int], ...] | None:
    """What she owes at a meeting on `day`, in the order a payment pays it. None: no loan from the
    loans module, so the turn splits by interest on principal (ledger.engine rule 2)."""
    mine = member_loans(session, group_id, member_id)
    if not mine.loans:
        return None
    return owed_from(mine, day, rate_percent=rate_percent, meetings_per_month=meetings_per_month)


def owed_for(session: Session, group_id: str, member_id: str, day: date) -> tuple[tuple[str, int], ...] | None:
    """`owed_now` with the bylaws in force on the day."""
    from ..registry.bylaws import bylaws_on

    mine = member_loans(session, group_id, member_id)
    if not mine.loans:
        return None
    rules = bylaws_on(session, group_id, day).rules
    return owed_from(mine, day, rate_percent=rules.loan_interest_percent_per_month,
                     meetings_per_month=rules.meetings_per_month)


def owed_from(mine: MemberLoans, day: date, *, rate_percent: int, meetings_per_month: int,
              only: str | None = None) -> tuple[tuple[str, int], ...]:
    slots = sorted((s for st in mine.loans if only is None or st.loan.id == only for s in st.due_by(day)),
                   key=lambda s: (s.due_on, s.order, s.number))
    late = [s for s in slots if s.due_on < day]
    today_ = [s for s in slots if s.due_on == day]
    owed: list[tuple[str, int]] = []
    for s in late:
        owed += [(INT, s.unpaid_interest), (PRIN, s.unpaid_principal)]
    owed += [(INT, s.unpaid_interest) for s in today_]
    if only is None and mine.legacy:
        owed.append((INT, interest_due(mine.legacy, rate_percent, meetings_per_month)))
    owed += [(PRIN, s.unpaid_principal) for s in today_]
    return tuple((kind, amount) for kind, amount in owed if amount)


def split_repayment(session: Session, loan_id: str, amount: int, day: date) -> RepaymentSplit:
    """`split_repayment`: how a payment on this loan on `day` splits: overdue first, then the
    interest due, then principal; beyond all its principal is excess."""
    loan = get_loan(session, loan_id)
    mine = member_loans(session, loan.group_id, loan.member_id)
    state = mine.by_id(loan_id)
    owed = owed_from(mine, day, rate_percent=0, meetings_per_month=1, only=loan_id)
    return split_owed(amount, state.outstanding, owed)


@dataclass(frozen=True)
class Overdue:
    days_late: int
    amount: int              # unpaid interest and principal of instalments due before the day
    interest: int
    principal: int
    instalments: int
    bucket: str              # on_time | 1_30 | 31_90 | over_90


def overdue_in(slots: Iterable[Slot], day: date) -> Overdue:
    late = sorted((s for s in slots if s.due_on < day and s.unpaid), key=lambda s: s.due_on)
    days = (day - late[0].due_on).days if late else 0
    interest = sum(s.unpaid_interest for s in late)
    principal = sum(s.unpaid_principal for s in late)
    return Overdue(days, interest + principal, interest, principal, len(late), bucket(days))


def overdue_of(session: Session, loan_id: str, day: date) -> Overdue:
    """`overdue_of`: days late (from the oldest instalment not paid in full), amount and bucket."""
    loan = get_loan(session, loan_id)
    return overdue_in(member_loans(session, loan.group_id, loan.member_id).by_id(loan_id).live_slots(), day)


def member_overdue(session: Session, group_id: str, member_id: str, day: date) -> Overdue:
    """All her loans together: the oldest late instalment sets the days and the bucket."""
    mine = member_loans(session, group_id, member_id)
    return overdue_in([s for st in mine.loans for s in st.live_slots()], day)


# ---- Loans as records --------------------------------------------------------------------------

def get_loan(session: Session, loan_id: str) -> Loan:
    loan = session.get(Loan, loan_id)
    if loan is None:
        raise api_error("unknown_loan", "loan_unknown", 404)
    return loan


def loans_of(session: Session, group_id: str, member_id: str | None = None) -> list[Loan]:
    query = select(Loan).where(Loan.group_id == group_id)
    if member_id is not None:
        query = query.where(Loan.member_id == member_id)
    return list(session.exec(query.order_by(Loan.created_at, Loan.id)).all())


def _is_settled(state: LoanState, day: date) -> bool:
    return state.schedule is not None and state.outstanding == 0 and not state.due_by(day)


def refresh_status(session: Session, group_id: str, member_id: str, day: date) -> list[Loan]:
    """After money moved on her loan account: a loan with nothing left to pay closes; one that a
    correction re-opened is active again. Written-off loans stay written off. Returns the loans closed now."""
    closed = []
    for state in member_loans(session, group_id, member_id).loans:
        loan = state.loan
        if loan.status in (WRITTEN_OFF, REVERSED):
            continue
        if state.reversed:
            loan.status, loan.closed_on = REVERSED, day
            session.add(loan)
            continue
        settled = _is_settled(state, day)
        if settled and loan.status != CLOSED:
            loan.status, loan.closed_on = CLOSED, day
            closed.append(loan)
        elif not settled and loan.status == CLOSED:
            loan.status, loan.closed_on = ACTIVE, None
        session.add(loan)
    session.flush()
    return closed


def close_loan(session: Session, loan_id: str, day: date) -> Loan:
    """`close_loan`: a loan closes only when its principal and every instalment due are paid."""
    loan = get_loan(session, loan_id)
    if loan.status == WRITTEN_OFF:
        fail("loan_written_off", "loan_written_off", 409)
    state = member_loans(session, loan.group_id, loan.member_id).by_id(loan_id)
    if not _is_settled(state, day):
        fail("loan_not_repaid", "loan_not_repaid", 409)
    refresh_status(session, loan.group_id, loan.member_id, day)
    return loan
