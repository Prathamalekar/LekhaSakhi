"""Is the group ready for its next bank loan, the revolving fund or the community investment fund?

Every figure comes from the books and the dated rules file (planner/rules.yaml) and is said as an
estimate: the bank or the mission decides.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from sqlmodel import Session

from ..ledger.positions import group_totals, meetings_with_savings
from ..ledger.seals import last_seal
from ..loans.group_loans import borrowing_history
from ..loans.repayment import loans_of, member_overdue
from ..loans.requests import credit_plan
from ..meetings.schedule import HELD, MISSED, plan_meetings
from ..models import Group
from ..registry.bylaws import history
from ..registry.members import members_of
from .schemes import per_period

RULES_FILE = Path(__file__).resolve().parent / "rules.yaml"
SAVE_OVER_MONTHS = 6          # loan_readiness spreads a gap over this many months of meetings
UP_TO_DATE_DAYS = 45          # the books count as up to date when the last seal is this recent


@lru_cache(maxsize=1)
def rules() -> dict[str, Any]:
    with RULES_FILE.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _months_between(start: date, day: date) -> int:
    return max(0, (day.year - start.year) * 12 + day.month - start.month - (day.day < start.day))


def group_age_months(session: Session, group: Group, day: date) -> int | None:
    started = group.formation_date
    return None if started is None else _months_between(started, day)


def _active_members(session: Session, group_id: str) -> int:
    return sum(1 for m in members_of(session, group_id) if m.left_on is None)


@dataclass(frozen=True)
class LoanReadiness:
    dose: int
    corpus: int                 # members' savings and the group's own earnings
    likely: int                 # the loan the bank's multiple and floor suggest now
    times_corpus: int | None
    at_least: int
    want: int | None
    gap: int                    # more corpus needed for `want` (0 when none asked or already enough)
    per_member_per_meeting: int
    meetings: int
    members: int
    months_old: int | None

    def facts(self) -> dict[str, Any]:
        return {"dose": self.dose, "corpus": self.corpus, "likely_loan": self.likely,
                "times_corpus": self.times_corpus, "at_least": self.at_least, "want": self.want, "gap": self.gap,
                "per_member_per_meeting": self.per_member_per_meeting, "meetings_to_save_in": self.meetings,
                "members": self.members, "months_old": self.months_old, "estimate": True}


def loan_readiness(session: Session, group: Group, day: date, want: int | None = None) -> LoanReadiness:
    """`loan_readiness`: the next bank dose, the likely loan from today's corpus, and, for a loan she
    names, how much more the group must save (per member per meeting over the next six months)."""
    doses = rules()["bank_linkage"]["doses"]
    dose = min(borrowing_history(session, group.id).get("Bank", 0) + 1, doses[-1]["dose"])
    rule = next(d for d in doses if d["dose"] == dose)
    totals = group_totals(session, group.id)
    corpus = max(0, totals.savings + max(0, totals.earnings))
    times = rule.get("times_corpus")
    likely = max(times * corpus, rule["at_least"]) if times else rule["at_least"]
    gap = 0
    if want and times:
        gap = max(0, per_period(want, times) - corpus)
    members = _active_members(session, group.id)
    upcoming = [p for p in plan_meetings(session, group.id, day, day + timedelta(days=30 * SAVE_OVER_MONTHS),
                                         today=day) if p.status != MISSED] if _has_bylaws(session, group.id, day) else []
    meetings = len(upcoming) or SAVE_OVER_MONTHS
    per = per_period(gap, members * meetings) if gap and members else 0
    return LoanReadiness(dose, corpus, likely, times, rule["at_least"], want, gap, per, meetings, members,
                         group_age_months(session, group, day))


def _has_bylaws(session: Session, group_id: str, day: date) -> bool:
    return bool(history(session, group_id))


@dataclass(frozen=True)
class Check:
    name: str                   # meetings | savings | lending | repayment | accounts | age | plan
    ok: bool | None             # None: not enough history to tell
    value: Any = None
    needed: Any = None


@dataclass(frozen=True)
class FundReadiness:
    panchasutra: list[Check]
    funds: dict[str, dict[str, Any]] = field(default_factory=dict)   # fund -> {ready, missing}

    def facts(self) -> dict[str, Any]:
        return {"panchasutra": [{"name": c.name, "ok": c.ok, "value": c.value, "needed": c.needed}
                                for c in self.panchasutra],
                "funds": self.funds, "estimate": True}


def panchasutra(session: Session, group: Group, day: date) -> list[Check]:
    """The five habits from the books over the rules' window: regular meetings, regular savings,
    internal lending, timely repayment, and up-to-date books."""
    p = rules()["panchasutra"]
    start = day - timedelta(days=30 * p["months"])
    checks: list[Check] = []
    if _has_bylaws(session, group.id, day):
        plan = plan_meetings(session, group.id, start, day, today=day)
        held = [m.meeting_id for m in plan if m.status == HELD and m.meeting_id]
        due = sum(1 for m in plan if m.status in (HELD, MISSED))
        share = round(len(held) / due, 2) if due else None
        checks.append(Check("meetings", None if share is None else share >= p["meetings_share"], share,
                            p["meetings_share"]))
        saved = meetings_with_savings(session, group.id, held)
        s_share = round(len(saved) / len(held), 2) if held else None
        checks.append(Check("savings", None if s_share is None else s_share >= p["savings_share"], s_share,
                            p["savings_share"]))
    else:
        checks += [Check("meetings", None), Check("savings", None)]
    borrowers = {loan.member_id for loan in loans_of(session, group.id)}
    checks.append(Check("lending", bool(borrowers), len(borrowers), 1))
    late = sum(1 for m in borrowers if member_overdue(session, group.id, m, day).days_late > 0)
    late_share = round(late / len(borrowers), 2) if borrowers else None
    checks.append(Check("repayment", None if late_share is None else late_share <= p["overdue_share"], late_share,
                        p["overdue_share"]))
    seal = last_seal(session, group.id)
    days = None if seal is None else (day - seal.created_at.date()).days
    checks.append(Check("accounts", None if days is None else days <= UP_TO_DATE_DAYS, days, UP_TO_DATE_DAYS))
    return checks


def fund_readiness(session: Session, group: Group, day: date) -> FundReadiness:
    """`fund_readiness`: the Panchasutra, then the revolving fund and the community investment
    fund, each with what is missing."""
    checks = panchasutra(session, group, day)
    failing = [c.name for c in checks if c.ok is False]
    unknown = [c.name for c in checks if c.ok is None]
    months = group_age_months(session, group, day)
    taken = borrowing_history(session, group.id)
    f = rules()["funds"]
    funds: dict[str, dict[str, Any]] = {}
    for name, need in (("revolving_fund", f["revolving_fund"]), ("community_investment_fund",
                                                                  f["community_investment_fund"])):
        missing = list(failing)
        if months is None:
            missing.append("formation_date")
        elif months < need["months_since_forming"]:
            missing.append("age")
        if need.get("needs_micro_credit_plan") and not credit_plan(session, group.id, today=day)["rows"]:
            missing.append("plan")
        kind = "rf" if name == "revolving_fund" else "cif"
        funds[name] = {"ready": not missing and not unknown, "missing": missing, "unknown": unknown,
                       "already_received": taken.get(kind, 0) > 0, "months_needed": need["months_since_forming"],
                       "amount_min": need.get("amount_min"), "amount_max": need.get("amount_max")}
    return FundReadiness(checks, funds)
