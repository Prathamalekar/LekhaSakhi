"""The group's rules (bylaws), versioned by the date they take effect.

`bylaws_on(group, day)` is the only way to read them: every calculation asks for the rules in
force on its own date, never a copy kept elsewhere. A change is a new version with a spoken
resolution; old versions stay, so a past meeting can be recalculated with its own rules.
A new version cannot start before the last sealed meeting: sealed books are never re-ruled.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from datetime import date

from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.money import rupees
from ..core.hashing import canonical_json
from .models import Bylaws

FREQUENCIES = ("weekly", "fortnightly", "monthly")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ROUNDING = ("half_up",)                  # today's interest maths (ledger.engine.interest_due)
SHARE_OUT = ("proportional", "equal")
INTEREST_METHODS = ("declining", "flat")   # loans.schedule.make_schedule
MAX_LOAN_MONTHS = 120
MEETINGS_PER_MONTH = {"monthly": 1, "fortnightly": 2, "weekly": 4}
MAX_RATE = 10                            # percent a month


@dataclass(frozen=True)
class Rules:
    """One version's rules. Money is whole rupees; rates are whole percents."""
    meeting_frequency: str = "monthly"
    meeting_day: str = ""                # weekly/fortnightly: a weekday; monthly: "1".."28"; "" not fixed
    compulsory_savings: int = 100        # LokOS "compulsory savings amount", each meeting
    voluntary_savings: int = 0           # LokOS "voluntary savings amount" (0: none)
    savings_interest_percent_per_year: int = 0   # LokOS "interest rate on savings"
    loan_interest_percent_per_month: int = 1
    late_fine: int = 0
    absence_fine: int = 0
    max_loan: int = 0                    # 0: no fixed limit
    max_amount: int = 0                  # the largest single amount one entry may carry; 0: no limit
    loan_multiple_of_savings: int = 0    # 0: no limit by savings
    large_loan_from: int = 10_000        # a loan this size or more needs all three office bearers
    loan_period_months: int = 12         # the longest loan the group gives, in months
    loan_interest_method: str = "declining"   # declining balance, or flat on the amount lent
    loan_moratorium_months: int = 0      # months of interest only before principal starts
    rounding: str = "half_up"
    share_out: str = "proportional"

    @property
    def meetings_per_month(self) -> int:
        return MEETINGS_PER_MONTH[self.meeting_frequency]


@dataclass(frozen=True)
class BylawsVersion:
    group_id: str
    version: int
    effective_from: date
    rules: Rules
    resolution: str


def check_rules(values: dict) -> Rules:
    """Rules from a dict, or a spoken refusal naming what is wrong."""
    known = {f.name for f in fields(Rules)}
    if set(values) - known:
        fail("bylaws_unknown", "bylaws_unknown", 422)
    rules = Rules(**{**asdict(Rules()), **values})
    if rules.meeting_frequency not in FREQUENCIES:
        fail("bylaws_frequency", "bylaws_frequency", 422)
    day = rules.meeting_day
    if day and rules.meeting_frequency == "monthly" and not (day.isdigit() and 1 <= int(day) <= 28):
        fail("bylaws_meeting_day", "bylaws_meeting_day", 422)
    if day and rules.meeting_frequency != "monthly" and day not in WEEKDAYS:
        fail("bylaws_meeting_day", "bylaws_meeting_day", 422)
    for name in ("compulsory_savings", "voluntary_savings", "late_fine", "absence_fine", "max_loan",
                 "max_amount", "large_loan_from"):
        value = getattr(rules, name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            fail("bylaws_whole_rupees", "bylaws_whole_rupees", 422)
    for name, top in (("savings_interest_percent_per_year", 36), ("loan_interest_percent_per_month", MAX_RATE),
                      ("loan_multiple_of_savings", 20)):
        value = getattr(rules, name)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= top:
            fail("bylaws_rate", "bylaws_rate", 422)
    for name, low, top in (("loan_period_months", 1, MAX_LOAN_MONTHS),
                           ("loan_moratorium_months", 0, MAX_LOAN_MONTHS - 1)):
        value = getattr(rules, name)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= top:
            fail("bylaws_loan_period", "bylaws_loan_period", 422)
    if rules.loan_moratorium_months >= rules.loan_period_months:
        fail("bylaws_loan_period", "bylaws_loan_period", 422)
    if rules.loan_interest_method not in INTEREST_METHODS:
        fail("bylaws_unknown", "bylaws_unknown", 422)
    if rules.rounding not in ROUNDING or rules.share_out not in SHARE_OUT:
        fail("bylaws_unknown", "bylaws_unknown", 422)
    return rules


def _versions(session: Session, group_id: str) -> list[Bylaws]:
    return list(session.exec(select(Bylaws).where(Bylaws.group_id == group_id).order_by(Bylaws.version)).all())


def _as_version(row: Bylaws) -> BylawsVersion:
    return BylawsVersion(row.group_id, row.version, row.effective_from, Rules(**json.loads(row.rules)),
                         row.resolution)


def history(session: Session, group_id: str) -> list[BylawsVersion]:
    return [_as_version(r) for r in _versions(session, group_id)]


def set_bylaws(session: Session, group_id: str, rules: dict, *, effective_from: date, resolution: str,
               set_by: str) -> BylawsVersion:
    """A new version of the group's rules from a date. The old versions stay."""
    from ..ledger.seals import last_seal
    from ..models import Meeting

    checked = check_rules(rules)
    clean = " ".join(resolution.split())[:500]
    if not clean:
        fail("resolution_required", "bylaws_resolution_required", 422)
    versions = _versions(session, group_id)
    if versions and effective_from < versions[-1].effective_from:
        fail("bylaws_backdated", "bylaws_backdated", 409)
    seal = last_seal(session, group_id)
    sealed_meeting = session.get(Meeting, seal.meeting_id) if seal else None
    if sealed_meeting is not None and effective_from <= sealed_meeting.date:
        fail("bylaws_backdated", "bylaws_backdated", 409)
    row = Bylaws(group_id=group_id, version=(versions[-1].version + 1) if versions else 1,
                 effective_from=effective_from, rules=canonical_json(asdict(checked)).decode("utf-8"),
                 resolution=clean, set_by=set_by)
    session.add(row)
    session.flush()
    return _as_version(row)


def bylaws_on(session: Session, group_id: str, day: date) -> BylawsVersion:
    """The rules in force on this date: the latest version that started on or before it. The
    first version is the group's founding rules, so it also covers any day before its date."""
    row = session.exec(select(Bylaws).where(Bylaws.group_id == group_id, Bylaws.effective_from <= day)
                       .order_by(Bylaws.effective_from.desc(), Bylaws.version.desc())).first()  # type: ignore[attr-defined]
    if row is None:
        row = session.exec(select(Bylaws).where(Bylaws.group_id == group_id, Bylaws.version == 1)).first()
    if row is None:
        raise api_error("no_bylaws", "bylaws_none", 409)
    return _as_version(row)


def check_amount(session: Session, group_id: str, amount: object, *, day: date, what: str = "amount") -> int:
    """`rupees` with the group's limit: whole rupees, and no more than the bylaws' `max_amount` for one
    entry (a misheard "ek lakh" for "ek hazaar" is refused, not saved). A group without bylaws, or
    with `max_amount` 0, has no limit. Loans have their own limit (`max_loan`); a loan the group
    borrows is limited by its lender, not here."""
    limit = bylaws_on(session, group_id, day).rules.max_amount if history(session, group_id) else 0
    try:
        return rupees(amount, what, limit=limit or None)
    except ValueError:
        if isinstance(amount, int) and amount >= 0:
            fail("above_limit", "amount_above_limit", 422, limit=limit)
        raise
