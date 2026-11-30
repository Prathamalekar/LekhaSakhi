"""The money rules. The one part of the app no AI model may touch.

Pure functions over whole-rupee integers, so every rule is a plain unit test:

1. Whole rupees as int. A float, a bool or a negative amount raises.
2. Interest due = 1% of outstanding principal, rounded to the nearest rupee (half up).
3. A repayment pays interest first; the rest reduces principal, never below zero.
   Anything left over is "excess" and flagged unusual.
4. A repayment smaller than the interest due counts entirely as interest, and
   the shortfall is reported for the screen. Unpaid interest is not carried forward.
5. Balances change only when entries are confirmed (apply_confirmed).
6. A correction marks old entries "corrected" and adds new pending ones. Nothing is overwritten.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable

SAVINGS, INTEREST, PRINCIPAL, FINE = "savings", "interest", "principal", "fine"
PENDING, CONFIRMED, CORRECTED = "pending", "confirmed", "corrected"
# Which spoken field each stored row type comes from.
FIELD_OF_TYPE = {SAVINGS: "savings", INTEREST: "repayment", PRINCIPAL: "repayment", FINE: "fine"}
MAX_AMOUNT = 50_000


def rupees(value: object, what: str = "amount") -> int:
    """Accept only whole, non-negative rupees as int. No floats anywhere in the money path."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{what} must be whole rupees as int, got {value!r}")
    if value < 0:
        raise ValueError(f"{what} cannot be negative: {value}")
    return value


@dataclass(frozen=True)
class GroupRules:
    savings_per_meeting: int = 100
    interest_rate_percent_per_month: int = 1


@dataclass(frozen=True)
class Balance:
    savings_total: int
    loan_principal: int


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
    member_id: int | None = None

    def __post_init__(self) -> None:
        rupees(self.amount, self.type)

    @property
    def field(self) -> str:
        return FIELD_OF_TYPE[self.type]


def interest_due(principal: int, rate_percent: int) -> int:
    """1% of 5,000 = 50. Rounded to the nearest rupee, halves up (2,550 at 1% = 26)."""
    rupees(principal, "principal")
    rupees(rate_percent, "rate")
    return (principal * rate_percent + 50) // 100


def split_repayment(repayment: int, principal: int, rate_percent: int) -> RepaymentSplit:
    rupees(repayment, "repayment")
    due = interest_due(principal, rate_percent)
    if repayment <= due:
        return RepaymentSplit(due, repayment, 0, due - repayment, 0)
    to_principal = min(repayment - due, principal)
    return RepaymentSplit(due, due, to_principal, 0, repayment - due - to_principal)


def plan_entries(payment: Payment, balance: Balance, rules: GroupRules,
                 member_id: int | None = None) -> list[Entry]:
    """The pending rows for one payment: savings, interest, principal, fine (zeros skipped)."""
    entries: list[Entry] = []
    if payment.savings:
        entries.append(Entry(SAVINGS, payment.savings, member_id=member_id))
    if payment.repayment:
        split = split_repayment(payment.repayment, balance.loan_principal,
                                rules.interest_rate_percent_per_month)
        if split.interest:
            entries.append(Entry(INTEREST, split.interest, member_id=member_id))
        if split.principal:
            entries.append(Entry(PRINCIPAL, split.principal, member_id=member_id))
    if payment.fine:
        entries.append(Entry(FINE, payment.fine, member_id=member_id))
    return entries


def unusual_reasons(payment: Payment, balance: Balance, rules: GroupRules) -> list[str]:
    """Why an amount looks off. Unusual means ask the member, never reject."""
    reasons: list[str] = []
    if payment.savings != rules.savings_per_meeting:
        reasons.append("savings_not_usual")
    due = interest_due(balance.loan_principal, rules.interest_rate_percent_per_month)
    if payment.repayment > balance.loan_principal + due:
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
            rules: GroupRules, member_id: int | None = None) -> list[Entry]:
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


# ---- The group fund (docs/ARCHITECTURE.md, money rules 8 and 9) -------------------------------

LOAN, WITHDRAWAL, DEPOSIT = "loan", "withdrawal", "deposit"


@dataclass(frozen=True)
class FundPlan:
    """What a fund action would do. Nothing changes until it is confirmed."""
    kind: str
    amount: int
    balance_before: Balance
    balance_after: Balance
    fund_before: int
    fund_after: int
    problems: list[str]        # blocking: the action can't be done
    warnings: list[str]        # unusual: ask, don't refuse


def plan_fund_action(kind: str, amount: int, balance: Balance, fund: int) -> FundPlan:
    """Loan from the fund (fund down, loan up), return savings (fund down, savings down), add savings (both up)."""
    rupees(amount, "amount")
    rupees(fund, "fund")
    problems: list[str] = []
    warnings: list[str] = []
    if amount == 0:
        problems.append("zero_amount")
    if amount > MAX_AMOUNT:
        problems.append("above_max")
    if amount % 10:
        warnings.append("not_multiple_of_10")
    if kind == LOAN:
        if amount > fund:
            problems.append("not_enough_in_fund")
        after, fund_after = Balance(balance.savings_total, balance.loan_principal + amount), fund - amount
    elif kind == WITHDRAWAL:
        if amount > balance.savings_total:
            problems.append("not_enough_savings")
        if amount > fund:
            problems.append("not_enough_in_fund")
        after, fund_after = Balance(balance.savings_total - amount, balance.loan_principal), fund - amount
    elif kind == DEPOSIT:
        after, fund_after = Balance(balance.savings_total + amount, balance.loan_principal), fund + amount
    else:
        raise ValueError(f"unknown fund action: {kind}")
    if problems:   # never show a negative balance, even in a refused plan
        after, fund_after = balance, fund
    return FundPlan(kind, amount, balance, after, fund, fund_after, problems, warnings)


def fund_after_payment(fund: int, newly_confirmed: Iterable[Entry]) -> int:
    """Confirmed savings, interest, principal and fines go into the group fund."""
    rupees(fund, "fund")
    return fund + sum(e.amount for e in newly_confirmed if e.status == CONFIRMED)
