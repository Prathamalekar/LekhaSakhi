"""The money rules. The one part of the app no AI model may touch.

Pure functions over whole-rupee integers, so every rule is a plain unit test:

1. Whole rupees as int. A float, a bool or a negative amount raises.
2. Interest due = 1% of outstanding principal, rounded to the nearest rupee (half up).
3. A repayment pays interest first; the rest reduces principal, never below zero.
   Anything left over is "excess" and flagged unusual.
4. A repayment smaller than the interest due counts entirely as interest, and
   the shortfall is reported for the screen. Unpaid interest is not carried forward.
   A loan with a schedule (the loans module) says instead what is owed now, in the order it is
   paid (`Balance.owed`): overdue instalments first, then interest, then principal.
5. Balances change only when entries are confirmed (apply_confirmed).
6. A correction marks old entries "corrected" and adds new pending ones. Nothing is overwritten.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

from ..core.money import rupees

SAVINGS, INTEREST, PRINCIPAL, FINE = "savings", "interest", "principal", "fine"
PENDING, CONFIRMED, CORRECTED = "pending", "confirmed", "corrected"
# Which spoken field each stored row type comes from.
FIELD_OF_TYPE = {SAVINGS: "savings", INTEREST: "repayment", PRINCIPAL: "repayment", FINE: "fine"}
MAX_AMOUNT = 50_000

MEETINGS_PER_MONTH = {"monthly": 1, "fortnightly": 2, "weekly": 4}


@dataclass(frozen=True)
class GroupRules:
    savings_per_meeting: int = 100
    interest_rate_percent_per_month: int = 1
    meetings_per_month: int = 1           # monthly 1, fortnightly 2, weekly 4


@dataclass(frozen=True)
class Balance:
    savings_total: int
    loan_principal: int
    # What her loans' schedules say is owed now, in the order it is paid: ("interest" | "principal",
    # amount), from loans.repayment.owed_now. None: no schedule, interest on principal (rule 2).
    owed: tuple[tuple[str, int], ...] | None = None


@dataclass(frozen=True)
class Payment:
    """What the member said, after she confirmed the read-back."""
    savings: int = 0
    repayment: int = 0
    fine: int = 0

    def __post_init__(self) -> None:
        for f in ("savings", "repayment", "fine"):
            rupees(getattr(self, f), f)

    @property
    def total(self) -> int:
        return self.savings + self.repayment + self.fine


@dataclass(frozen=True)
class RepaymentSplit:
    interest_due: int
    interest: int
    principal: int
    shortfall: int  # interest due that this repayment did not cover
    excess: int     # money beyond interest + all remaining principal


@dataclass(frozen=True)
class Entry:
    """One stored row. One spoken payment becomes up to four rows."""
    type: str
    amount: int
    status: str = PENDING
    member_id: str | None = None

    def __post_init__(self) -> None:
        rupees(self.amount, self.type)

    @property
    def field(self) -> str:
        return FIELD_OF_TYPE[self.type]


def interest_due(principal: int, rate_percent: int, meetings_per_month: int = 1) -> int:
    """The monthly rate, shared over the month's meetings. 1% of 5,000 monthly = 50; weekly = 12.50 -> 13.
    Rounded to the nearest rupee, halves up (2,550 at 1% monthly = 26). Integer maths only."""
    rupees(principal, "principal")
    rupees(rate_percent, "rate")
    k = max(1, meetings_per_month)
    return (2 * principal * rate_percent + 100 * k) // (200 * k)


def interest_now(balance: Balance, rules: GroupRules) -> int:
    """The interest she owes at this meeting: from her schedules if she has any, else rule 2."""
    if balance.owed is not None:
        return sum(amount for kind, amount in balance.owed if kind == INTEREST)
    return interest_due(balance.loan_principal, rules.interest_rate_percent_per_month, rules.meetings_per_month)


def split_owed(repayment: int, principal: int, owed: tuple[tuple[str, int], ...]) -> RepaymentSplit:
    """Pay what is owed in its order, then the rest off principal; beyond all principal is excess."""
    left, interest, to_principal = repayment, 0, 0
    for kind, amount in owed:
        take = min(left, amount)
        left -= take
        if kind == INTEREST:
            interest += take
        else:
            to_principal += take
    more = min(left, principal - to_principal)
    due = sum(amount for kind, amount in owed if kind == INTEREST)
    return RepaymentSplit(due, interest, to_principal + more, due - interest, left - more)


def split_repayment(repayment: int, principal: int, rate_percent: int, meetings_per_month: int = 1,
                    owed: tuple[tuple[str, int], ...] | None = None) -> RepaymentSplit:
    rupees(repayment, "repayment")
    if owed is not None:
        return split_owed(repayment, principal, owed)
    due = interest_due(principal, rate_percent, meetings_per_month)
    if repayment <= due:
        return RepaymentSplit(due, repayment, 0, due - repayment, 0)
    to_principal = min(repayment - due, principal)
    return RepaymentSplit(due, due, to_principal, 0, repayment - due - to_principal)


def plan_entries(payment: Payment, balance: Balance, rules: GroupRules,
                 member_id: str | None = None) -> list[Entry]:
    """The pending rows for one payment: savings, interest, principal, fine (zeros skipped)."""
    entries: list[Entry] = []
    if payment.savings:
        entries.append(Entry(SAVINGS, payment.savings, member_id=member_id))
    if payment.repayment:
        split = split_repayment(payment.repayment, balance.loan_principal,
                                rules.interest_rate_percent_per_month, rules.meetings_per_month, balance.owed)
        if split.interest:
            entries.append(Entry(INTEREST, split.interest, member_id=member_id))
        if split.principal:
            entries.append(Entry(PRINCIPAL, split.principal, member_id=member_id))
    if payment.fine:
        entries.append(Entry(FINE, payment.fine, member_id=member_id))
    return entries


def payment_from_total(total: int, balance: Balance, rules: GroupRules) -> Payment:
    """A total with no split, by definition: bachat first (up to the group's savings per meeting),
    the rest is kisht if she has a loan. No loan: it is all bachat."""
    rupees(total, "total")
    if balance.loan_principal == 0:
        return Payment(savings=total)
    savings = min(total, rules.savings_per_meeting)
    return Payment(savings=savings, repayment=total - savings)


def normalise_payment(payment: Payment, balance: Balance, rules: GroupRules) -> tuple[Payment, list[str]]:
    """Kisht can't be more than her loan plus the interest due (no loan: no kisht at all).
    Anything above that is her money all the same, so it is moved to her bachat and read back first."""
    most = balance.loan_principal + interest_now(balance, rules)
    if payment.repayment <= most:
        return payment, []
    extra = payment.repayment - most
    note = "no_loan_kisht_to_bachat" if most == 0 else "extra_kisht_to_bachat"
    return Payment(savings=payment.savings + extra, repayment=most, fine=payment.fine), [note]


def unusual_reasons(payment: Payment, balance: Balance, rules: GroupRules) -> list[str]:
    """Why an amount looks off. Unusual means ask the member, never reject."""
    reasons: list[str] = []
    if payment.savings != rules.savings_per_meeting:
        reasons.append("savings_not_usual")
    if payment.repayment > balance.loan_principal + interest_now(balance, rules):
        reasons.append("repayment_above_loan_plus_interest")
    if any(v % 10 for v in (payment.savings, payment.repayment, payment.fine)):
        reasons.append("not_multiple_of_10")
    if any(v > MAX_AMOUNT for v in (payment.savings, payment.repayment, payment.fine)):
        reasons.append("above_max")
    return reasons


def confirm(entries: Iterable[Entry]) -> list[Entry]:
    """After "haan": every pending row becomes confirmed. Others are untouched."""
    return [replace(e, status=CONFIRMED) if e.status == PENDING else e for e in entries]


def apply_confirmed(balance: Balance, newly_confirmed: Iterable[Entry]) -> Balance:
    """Update a member's balance with rows that were just confirmed.

    Savings add to her savings. Principal reduces her loan. Interest and fines
    are group income and do not change her balances.
    """
    savings, loan = balance.savings_total, balance.loan_principal
    for e in newly_confirmed:
        if e.status != CONFIRMED:
            raise ValueError(f"only confirmed entries change balances, got {e.status}")
        if e.type == SAVINGS:
            savings += e.amount
        elif e.type == PRINCIPAL:
            loan -= e.amount
    if loan < 0:
        raise ValueError("principal cannot go below zero")
    return Balance(savings, loan)


def field_totals(entries: Iterable[Entry], status: str | None = None) -> dict[str, int]:
    """Rows back into what was said: interest + principal = the किस्त she spoke."""
    totals = {"savings": 0, "repayment": 0, "fine": 0}
    for e in entries:
        if status is None or e.status == status:
            totals[e.field] += e.amount
    return totals


def type_totals(entries: Iterable[Entry], status: str | None = None) -> dict[str, int]:
    """Sum per stored row type: savings, interest, principal, fine (for the CSV)."""
    totals = {SAVINGS: 0, INTEREST: 0, PRINCIPAL: 0, FINE: 0}
    for e in entries:
        if status is None or e.status == status:
            totals[e.type] += e.amount
    return totals


def correct(entries: Iterable[Entry], field: str, new_amount: int, balance: Balance,
            rules: GroupRules, member_id: str | None = None) -> list[Entry]:
    """'nahi' -> 'kisht' -> 'chaar sau': mark that field's pending rows corrected, add new pending rows.

    The old rows stay in the list (and in the database) as history.
    """
    if field not in ("savings", "repayment", "fine"):
        raise ValueError(f"unknown field: {field}")
    rupees(new_amount, field)
    out = [replace(e, status=CORRECTED) if e.status == PENDING and e.field == field else e
           for e in entries]
    new_payment = Payment(**{field: new_amount})
    out += plan_entries(new_payment, balance, rules, member_id=member_id)
    return out


# ---- The khata (docs/ARCHITECTURE.md, definitions and money rules 8 and 9) ----------------------

LOAN, WITHDRAWAL, DEPOSIT = "loan", "withdrawal", "deposit"


@dataclass(frozen=True)
class Khata:
    """The group's money, computed from the members' balances: never a separate running number."""
    savings: int        # everyone's total bachat
    earnings: int       # opening earnings + every confirmed interest and fine
    loans_out: int      # loan principal currently with members

    @property
    def corpus(self) -> int:
        return self.savings + self.earnings

    @property
    def available(self) -> int:
        """What the group can lend or pay out now. Can be below zero if loans came from outside (a bank)."""
        return self.corpus - self.loans_out


def khata(balances: Iterable[Balance], opening_earnings: int, confirmed: Iterable[Entry]) -> Khata:
    rupees(opening_earnings, "opening earnings")
    balances = list(balances)
    earned = sum(e.amount for e in confirmed if e.status == CONFIRMED and e.type in (INTEREST, FINE))
    return Khata(savings=sum(b.savings_total for b in balances), earnings=opening_earnings + earned,
                 loans_out=sum(b.loan_principal for b in balances))


@dataclass(frozen=True)
class FundPlan:
    """What a khata action would do. Nothing changes until it is confirmed."""
    kind: str
    amount: int
    balance_before: Balance
    balance_after: Balance
    fund_before: int           # khata available before
    fund_after: int            # khata available after
    problems: list[str]        # blocking: the action can't be done
    warnings: list[str]        # unusual: ask, don't refuse


def plan_fund_action(kind: str, amount: int, balance: Balance, available: int) -> FundPlan:
    """Loan from the khata (her loan up), return savings (her savings down), add savings (her savings up).
    The khata moves only because her balance moves: it is computed from everyone's balances."""
    rupees(amount, "amount")
    problems: list[str] = []
    warnings: list[str] = []
    if amount == 0:
        problems.append("zero_amount")
    if amount > MAX_AMOUNT:
        problems.append("above_max")
    if amount % 10:
        warnings.append("not_multiple_of_10")
    if kind == LOAN:
        if amount > available:
            problems.append("not_enough_in_fund")
        after, fund_after = Balance(balance.savings_total, balance.loan_principal + amount), available - amount
    elif kind == WITHDRAWAL:
        if amount > balance.savings_total:
            problems.append("not_enough_savings")
        if amount > available:
            problems.append("not_enough_in_fund")
        after, fund_after = Balance(balance.savings_total - amount, balance.loan_principal), available - amount
    elif kind == DEPOSIT:
        after, fund_after = Balance(balance.savings_total + amount, balance.loan_principal), available + amount
    else:
        raise ValueError(f"unknown khata action: {kind}")
    if problems:   # a refused plan changes nothing
        after, fund_after = balance, available
    return FundPlan(kind, amount, balance, after, available, fund_after, problems, warnings)
