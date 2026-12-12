"""`make_schedule`: the instalments of a loan. Pure integer maths, so every rule is a unit test.

- Principal is shared equally over the instalments after the moratorium. Any rupees left over go
  one each to the first instalments, so the principal column sums to the loan, to the rupee.
- Declining balance (the default): each instalment's interest is on the principal still owed
  before it, as planned. Flat: interest on the amount lent for the whole period, worked out once
  and shared equally the same way.
- A moratorium is instalments of interest only.
- Interest is rounded to the nearest rupee, halves up. The rate is a fraction a month
  (rate_num / rate_den): a member's loan at 2% a month is 2/100; a group loan at 11.5% a year is
  1150/120000 (hundredths of a percent, over twelve months).
- Instalments fall monthly on the day of disbursement (the month's last day when it is shorter),
  or every 14 or 7 days.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from ..core.money import rupees

FREQUENCIES = ("monthly", "fortnightly", "weekly")
PER_MONTH = {"monthly": 1, "fortnightly": 2, "weekly": 4}
METHODS = ("declining", "flat")
BUCKETS = ((0, "on_time"), (30, "1_30"), (90, "31_90"))   # days late up to this -> bucket; more: over_90
OVER_90 = "over_90"


@dataclass(frozen=True)
class Instalment:
    number: int
    due_on: date
    principal: int
    interest: int

    @property
    def total(self) -> int:
        return self.principal + self.interest


def member_rate(percent_per_month: int) -> tuple[int, int]:
    return rupees(percent_per_month, "rate"), 100


def group_rate(bp_per_year: int) -> tuple[int, int]:
    return rupees(bp_per_year, "rate"), 120_000


def half_up(numerator: int, denominator: int) -> int:
    return (2 * numerator + denominator) // (2 * denominator)


def _add_months(day: date, months: int, anchor_day: int) -> date:
    month0 = day.month - 1 + months
    year, month = day.year + month0 // 12, month0 % 12 + 1
    return date(year, month, min(anchor_day, calendar.monthrange(year, month)[1]))


def due_dates(starts_on: date, frequency: str, count: int) -> list[date]:
    if frequency == "monthly":
        return [_add_months(starts_on, i, starts_on.day) for i in range(1, count + 1)]
    step = 14 if frequency == "fortnightly" else 7
    return [starts_on + timedelta(days=step * i) for i in range(1, count + 1)]


def _shares(total: int, count: int) -> list[int]:
    base, extra = divmod(total, count)
    return [base + (1 if i < extra else 0) for i in range(count)]


def check_terms(principal: int, months: int, moratorium_months: int, method: str, frequency: str) -> None:
    rupees(principal, "principal")
    if isinstance(months, bool) or not isinstance(months, int) or months < 1:
        raise ValueError("a loan needs at least one month")
    if isinstance(moratorium_months, bool) or not isinstance(moratorium_months, int) \
            or not 0 <= moratorium_months < months:
        raise ValueError("the moratorium must be shorter than the loan")
    if method not in METHODS or frequency not in FREQUENCIES:
        raise ValueError("unknown method or frequency")


def make_schedule(principal: int, rate: tuple[int, int], *, months: int, starts_on: date,
                  method: str = "declining", frequency: str = "monthly", moratorium_months: int = 0,
                  carried_interest: int = 0) -> list[Instalment]:
    """The instalments, in order. Sums: principal column = principal; total = principal + interest."""
    check_terms(principal, months, moratorium_months, method, frequency)
    rupees(carried_interest, "carried interest")
    rate_num, rate_den = rate
    k = PER_MONTH[frequency]
    count, quiet = months * k, moratorium_months * k
    principals = [0] * quiet + _shares(principal, count - quiet)
    if method == "flat":
        interests = _shares(half_up(principal * rate_num * months, rate_den), count)
    else:
        interests, balance = [], principal
        for part in principals:
            interests.append(half_up(balance * rate_num, rate_den * k))
            balance -= part
    interests[0] += carried_interest
    return [Instalment(i + 1, day, p, r)
            for i, (day, p, r) in enumerate(zip(due_dates(starts_on, frequency, count), principals, interests))]


def bucket(days_late: int) -> str:
    """LokOS's overdue buckets: on time, 1-30, 31-90, over 90 days."""
    for top, name in BUCKETS:
        if days_late <= top:
            return name
    return OVER_90
