"""Schemes she may join: the facts come from one checked YAML file per scheme (planner/schemes/).

`match_schemes` uses only what she has shared (her age, the insurance on her profile, the schemes she
joined, whether she has a daughter under ten) and always says "you may be eligible; the bank or the
office decides". `explain_sip` teaches what an SIP is: no fund names and no promised return.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from ..core.errors import api_error
from ..registry.models import Member

SCHEME_DIR = Path(__file__).resolve().parent / "schemes"
KINDS = ("life_insurance", "accident_insurance", "pension", "savings", "other")

# Her eligibility, as the app says it: never "you are eligible", only "you may be".
MAY, UNKNOWN, JOINED = "may", "unknown", "joined"

# explain_sip's range: a cautious and a good year-on-year return, for teaching only.
SIP_LOW_PERCENT, SIP_HIGH_PERCENT = 6, 12
SIP_MAX_YEARS, SIP_MAX_MONTHLY = 40, 100_000


@dataclass(frozen=True)
class Scheme:
    id: str
    name: str
    name_hi: str
    kind: str
    age_from: int | None
    age_to: int | None
    daughter_under: int | None
    needs: tuple[str, ...]
    amount: int | None              # whole rupees, each `every`; None when it depends on her (a chart)
    every: str                      # year | month | once
    how: str                        # auto_debit | cash | other
    at_most_per_year: int | None
    chart: dict[int, dict[int, int]]   # pension -> age at joining -> monthly contribution
    cover_from: str | None          # "MM-DD"
    pay_by: str | None              # "MM-DD"
    benefit: str
    documents: tuple[str, ...]
    where_to_apply: tuple[str, ...]
    lokos_insurance: str
    source: str
    checked_on: str
    checked_by: str

    @property
    def checked(self) -> bool:
        return bool(self.checked_by.strip())

    def facts(self) -> dict[str, Any]:
        """What the app (and the assistant) may say about it."""
        return {"id": self.id, "name": self.name, "name_hi": self.name_hi, "kind": self.kind,
                "age_from": self.age_from, "age_to": self.age_to, "daughter_under": self.daughter_under,
                "needs": list(self.needs), "amount": self.amount, "every": self.every, "how": self.how,
                "at_most_per_year": self.at_most_per_year, "cover_from": self.cover_from, "pay_by": self.pay_by,
                "benefit": self.benefit, "documents": list(self.documents),
                "where_to_apply": list(self.where_to_apply), "source": self.source, "checked": self.checked,
                "rate": self.rate()}

    def rate(self) -> dict[str, Any] | None:
        """This quarter's checked interest rate (planner.rates), or None: the bank or post office tells."""
        from ..core.time import today
        from .rates import rate_for

        return rate_for(self.id, today()) if self.kind == "savings" else None


def _int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"not a whole number: {value!r}")
    return value


def _scheme(data: dict[str, Any], stem: str) -> Scheme:
    if data.get("id") != stem:
        raise ValueError(f"{stem}.yaml: id must be {stem!r}")
    who, cost, dates = data.get("who_can_join") or {}, data.get("cost") or {}, data.get("dates") or {}
    if data.get("kind") not in KINDS:
        raise ValueError(f"{stem}.yaml: unknown kind {data.get('kind')!r}")
    if cost.get("every") not in ("year", "month", "once"):
        raise ValueError(f"{stem}.yaml: cost.every must be year, month or once")
    chart = {int(p): {int(a): int(v) for a, v in by_age.items()} for p, by_age in (cost.get("chart") or {}).items()}
    if cost.get("amount") is None and not chart:
        raise ValueError(f"{stem}.yaml: a cost needs an amount or a chart")
    return Scheme(id=stem, name=str(data["name"]), name_hi=str(data["name_hi"]), kind=data["kind"],
                  age_from=_int(who.get("age_from")), age_to=_int(who.get("age_to")),
                  daughter_under=_int(who.get("daughter_under")), needs=tuple(who.get("needs") or ()),
                  amount=_int(cost.get("amount")), every=cost["every"], how=str(cost.get("how", "other")),
                  at_most_per_year=_int(cost.get("at_most_per_year")), chart=chart,
                  cover_from=dates.get("cover_from"), pay_by=dates.get("pay_by"), benefit=str(data.get("benefit", "")),
                  documents=tuple(data.get("documents") or ()), where_to_apply=tuple(data.get("where_to_apply") or ()),
                  lokos_insurance=str(data.get("lokos_insurance", "")), source=str(data["source"]),
                  checked_on=str(data.get("checked_on", "")), checked_by=str(data.get("checked_by") or ""))


@lru_cache(maxsize=1)
def all_schemes() -> dict[str, Scheme]:
    """Every scheme file, by id. A broken file stops the app at start-up, not in front of her."""
    out: dict[str, Scheme] = {}
    for path in sorted(SCHEME_DIR.glob("*.yaml")):
        with path.open(encoding="utf-8") as f:
            out[path.stem] = _scheme(yaml.safe_load(f), path.stem)
    return out


def scheme_rules(scheme_id: str) -> Scheme:
    """`scheme_rules`: one scheme's facts, or a spoken "no such scheme"."""
    scheme = all_schemes().get(scheme_id)
    if scheme is None:
        raise api_error("unknown_scheme", "scheme_unknown", 404)
    return scheme


def age_on(member: Member, day: date) -> int | None:
    """Her age on the day: from her date of birth, else the age she gave, else unknown."""
    born = member.date_of_birth
    if born is not None:
        return day.year - born.year - ((day.month, day.day) < (born.month, born.day))
    return member.age_years


@dataclass(frozen=True)
class Match:
    scheme: Scheme
    status: str                     # may | unknown | joined
    reasons: list[str] = field(default_factory=list)   # reason codes the app says as phrases
    monthly: dict[int, int] = field(default_factory=dict)   # a chart's contribution at her age

    def facts(self) -> dict[str, Any]:
        return {**self.scheme.facts(), "status": self.status, "reasons": self.reasons,
                "contribution_at_her_age": {str(k): v for k, v in self.monthly.items()}}


def match_schemes(member: Member, day: date, *, joined: set[str] = frozenset(),
                  daughter_under_10: bool | None = None) -> list[Match]:
    """`match_schemes`: the schemes she may join, each with its reasons, from what she has shared.
    A scheme her age rules out is left out; one we cannot tell (no age, no word about a daughter) is
    kept as "unknown" so the app can ask."""
    age = age_on(member, day)
    have = (member.insurance_type or "").strip().upper()
    out = []
    for scheme in all_schemes().values():
        if scheme.id in joined or (scheme.lokos_insurance and scheme.lokos_insurance.upper() == have):
            out.append(Match(scheme, JOINED, ["already_joined"]))
            continue
        reasons, status = [], MAY
        if scheme.age_from is not None or scheme.age_to is not None:
            if age is None:
                status, reasons = UNKNOWN, [*reasons, "age_unknown"]
            elif (scheme.age_from is not None and age < scheme.age_from) or \
                    (scheme.age_to is not None and age > scheme.age_to):
                continue
            else:
                reasons.append("age_fits")
        if scheme.daughter_under is not None:
            if daughter_under_10 is False:
                continue
            if daughter_under_10 is None:
                status, reasons = UNKNOWN, [*reasons, "daughter_unknown"]
            else:
                reasons.append("has_daughter")
        monthly = {pension: by_age[age] for pension, by_age in scheme.chart.items() if age in by_age} \
            if age is not None else {}
        out.append(Match(scheme, status, reasons, monthly))
    return out


def _next(month_day: str, day: date) -> date:
    month, dom = (int(x) for x in month_day.split("-"))
    this_year = date(day.year, month, dom)
    return this_year if this_year >= day else date(day.year + 1, month, dom)


@dataclass(frozen=True)
class Due:
    scheme: str
    on: date | None          # None: every month, on the day the bank debits
    amount: int | None
    every: str


def premium_calendar(enrolments: list[tuple[str, int | None]], day: date) -> list[Due]:
    """`premium_calendar`: when money must be ready, for (scheme id, her amount) pairs. The two
    insurance premiums are auto-debited once a year before the cover year starts on 1 June; the
    pension is monthly."""
    out = []
    for scheme_id, amount in enrolments:
        scheme = all_schemes().get(scheme_id)
        if scheme is None:
            continue
        pay = amount if amount is not None else scheme.amount
        if scheme.every == "year" and scheme.pay_by:
            out.append(Due(scheme.id, _next(scheme.pay_by, day), pay, "year"))
        else:
            out.append(Due(scheme.id, None, pay, scheme.every))
    return sorted(out, key=lambda d: (d.on is None, d.on or day, d.scheme))


def _sip_value(monthly: int, months: int, percent_per_year: int) -> int:
    """Each month's saving grows at the yearly rate, compounded monthly, to the end. Rounded down:
    the app never overstates."""
    r = Fraction(percent_per_year, 1200)
    growth = (1 + r) ** months
    return int(monthly * (growth - 1) / r * (1 + r))


def explain_sip(monthly: int, years: int) -> dict[str, int]:
    """`explain_sip`: what a monthly SIP of this amount might become, as a range, with the money put
    in. Education only: the low and high rates are examples, not a promise, and no fund is named."""
    if isinstance(monthly, bool) or not isinstance(monthly, int) or not 0 < monthly <= SIP_MAX_MONTHLY:
        raise api_error("bad_amount", "sip_amount", 422)
    if isinstance(years, bool) or not isinstance(years, int) or not 0 < years <= SIP_MAX_YEARS:
        raise api_error("bad_years", "sip_years", 422)
    months = years * 12
    return {"monthly": monthly, "years": years, "paid_in": monthly * months,
            "low": _sip_value(monthly, months, SIP_LOW_PERCENT), "high": _sip_value(monthly, months, SIP_HIGH_PERCENT),
            "low_percent": SIP_LOW_PERCENT, "high_percent": SIP_HIGH_PERCENT}


def per_period(total: int, periods: int) -> int:
    """Whole rupees each period, rounded up so the goal is met."""
    return -(-total // periods) if periods > 0 else total


def refer(scheme: Scheme) -> "Line":
    """`refer`: which desk to go to, what to take, and what to say there, in her language. The bank
    or office decides; this only points her to the right place."""
    from ..core.phrases import Line, phrases, say

    def joined(lines: list[Line], sep: Line) -> Line:
        return Line(f" {sep.speak} ".join(x.speak for x in lines), f" {sep.show} ".join(x.show for x in lines))

    known = phrases()
    where = [say(f"scheme_where_{w}") for w in scheme.where_to_apply if f"scheme_where_{w}" in known]
    papers = [say(f"scheme_paper_{d}") for d in scheme.documents if f"scheme_paper_{d}" in known]
    return say("scheme_referral", name=(scheme.name_hi, scheme.name), where=joined(where, say("scheme_or")),
               papers=Line(", ".join(x.speak for x in papers), ", ".join(x.show for x in papers)))
