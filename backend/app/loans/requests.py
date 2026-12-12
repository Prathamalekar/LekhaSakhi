"""A member's loan, from her request to the group's decision. Nothing here moves money.

    request_loan ──read back, "haan"──▶ requested ──appraise──▶ appraised
        ──record_group_decision──▶ approved | declined
    approved ──loans.disburse.propose_disbursement──▶ the office bearers sign ──▶ disbursed

A request not decided by its validity date lapses. The appraisal says what the rules say (bylaw
limit, fund, overdue, attendance, savings, months in the group); the women decide.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, func, select

from ..core.errors import api_error, fail
from ..core.hashing import canonical_json
from ..core.ids import new_id
from ..core.phrases import Line, count_line, say
from ..core.time import now
from ..ledger.positions import group_totals, position_of
from ..meetings.models import Attendance, Meeting
from ..meetings.states import clean_text, require_open
from ..models import Member
from ..registry.bylaws import MAX_LOAN_MONTHS, bylaws_on, history
from .models import LoanRequest
from .repayment import member_loans, member_overdue
from .schedule import make_schedule, member_rate

DRAFT, REQUESTED, APPRAISED, APPROVED, DECLINED = "draft", "requested", "appraised", "approved", "declined"
CANCELLED, LAPSED, PROPOSED, DISBURSED = "cancelled", "lapsed", "proposed", "disbursed"
UNDECIDED = (REQUESTED, APPRAISED)
OPEN = (REQUESTED, APPRAISED, APPROVED, PROPOSED)
CATEGORIES = ("income", "consumption", "emergency", "education", "health", "housing", "other")
DEFAULT_VALIDITY = timedelta(days=90)


def _name(member: Member) -> tuple[str, str]:
    from ..voice.parse.names import person_from_row
    return person_from_row(member).name_devanagari, member.name_roman


def _months(n: int) -> Line:
    from ..voice.readback import to_words
    return Line(to_words(n), str(n))


def _longest(session: Session, group_id: str, day: date) -> int:
    return bylaws_on(session, group_id, day).rules.loan_period_months if history(session, group_id) \
        else MAX_LOAN_MONTHS


def get_request(session: Session, request_id: str) -> LoanRequest:
    row = session.get(LoanRequest, request_id)
    if row is None:
        raise api_error("unknown_loan_request", "loan_request_unknown", 404)
    return row


def lapse_if_due(session: Session, row: LoanRequest, today: date) -> LoanRequest:
    """A request not decided by its validity date lapses (and stays lapsed)."""
    if row.status in UNDECIDED and row.valid_until < today:
        row.status, row.decided_at = LAPSED, now()
        session.add(row)
        session.flush()
    return row


def erase_words(session: Session, member_id: str) -> int:
    """For trust.data_rights' erasure: her loan requests keep their amounts, dates and decisions,
    but no longer her words (the purpose as she said it, and what was heard)."""
    rows = session.exec(select(LoanRequest).where(LoanRequest.member_id == member_id)).all()
    for row in rows:
        row.purpose, row.utterance = "", ""
        session.add(row)
    session.flush()
    return len(rows)


def request_loan(session: Session, group_id: str, member_id: str, *, amount: int, purpose: str, period_months: int,
                 category: str = "income", valid_until: date | None = None, utterance: str = "",
                 requested_by: str, today: date, id: str | None = None) -> LoanRequest:
    """`request_loan`: LokOS's request fields, saved as a draft to be read back. "haan" makes it a request."""
    member = session.get(Member, member_id)
    if member is None or member.group_id != group_id:
        raise api_error("unknown_member", "attendance_unknown_member", 422)
    if member.status != "active":
        fail("member_not_active", "attendance_member_inactive", 409)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        fail("zero_amount", "action_need_amount", 422)
    clean = clean_text(purpose, 200)
    if not clean:
        fail("purpose_needed", "loan_purpose_needed", 422)
    if category not in CATEGORIES:
        fail("unknown_category", "loan_category", 422)
    if isinstance(period_months, bool) or not isinstance(period_months, int) \
            or not 1 <= period_months <= _longest(session, group_id, today):
        fail("loan_period_too_long", "loan_period_too_long", 422)
    valid_until = valid_until or today + DEFAULT_VALIDITY
    if valid_until < today:
        fail("loan_validity_past", "loan_validity_past", 422)
    row = LoanRequest(id=id or new_id(), group_id=group_id, member_id=member_id, amount=amount, purpose=clean,
                      category=category, period_months=period_months, valid_until=valid_until,
                      utterance=clean_text(utterance, 500), requested_by=requested_by)
    session.add(row)
    session.flush()
    return row


def read_back(session: Session, row: LoanRequest) -> Line:
    what = say("loan_request_readback", name=_name(session.get(Member, row.member_id)), amount=row.amount,
               months=_months(row.period_months), purpose=Line(row.purpose, row.purpose))
    question = say("rb_question")
    return Line(f"{what.speak} {question.speak}", f"{what.show} {question.show}")


def confirm_request(session: Session, row: LoanRequest, *, said: str) -> LoanRequest:
    """Her answer to the read-back: "haan" saves the request, "nahi" drops it."""
    from ..voice.parse.intents import NO, YES, yes_no

    if row.status != DRAFT:
        fail("not_draft", "loan_request_not_draft", 409)
    answer = yes_no(said)
    if answer == NO:
        row.status = CANCELLED
    elif answer == YES:
        row.status = REQUESTED
    else:
        fail("say_again", "turn_say_again", 422)
    session.add(row)
    session.flush()
    return row


# ---- Appraisal --------------------------------------------------------------------------------

@dataclass(frozen=True)
class Check:
    key: str           # months_in_group | attendance | savings | overdue | fund | bylaw_limit | repayment_capacity
    ok: bool | None    # None: said for the group to weigh, or not checked
    value: int | None
    limit: int | None
    line: Line


@dataclass(frozen=True)
class Appraisal:
    request_id: str
    amount: int
    checks: list[Check]

    @property
    def problems(self) -> list[str]:
        return [c.key for c in self.checks if c.ok is False]

    def as_dict(self) -> dict[str, Any]:
        return {"request_id": self.request_id, "amount": self.amount, "problems": self.problems,
                "checks": [{"key": c.key, "ok": c.ok, "value": c.value, "limit": c.limit,
                            "speak": c.line.speak, "show": c.line.show} for c in self.checks]}


def _months_between(start: date, end: date) -> int:
    return max((end.year - start.year) * 12 + end.month - start.month - (end.day < start.day), 0)


def attendance_of(session: Session, group_id: str, member_id: str, since: date, until: date) -> tuple[int, int]:
    """Meetings held in the group between the dates, and how many she was marked present at."""
    held = session.exec(select(func.count()).select_from(Meeting).where(
        Meeting.group_id == group_id, Meeting.type == "regular", Meeting.date >= since, Meeting.date <= until,
        Meeting.status.in_(("closed", "sealed")))).one()  # type: ignore[attr-defined]
    present = session.exec(select(func.count()).select_from(Attendance).join(
        Meeting, Meeting.id == Attendance.meeting_id).where(
        Meeting.group_id == group_id, Meeting.type == "regular", Meeting.date >= since, Meeting.date <= until,
        Meeting.status.in_(("closed", "sealed")), Attendance.member_id == member_id,  # type: ignore[attr-defined]
        Attendance.present == True)).one()  # noqa: E712
    return int(held), int(present)


def loan_limit(session: Session, group_id: str, member_id: str, day: date) -> int | None:
    """The most her bylaws let her borrow today: their limit, and their multiple of her savings.
    None when the bylaws set neither."""
    rules = bylaws_on(session, group_id, day).rules
    savings = position_of(session, group_id, member_id).savings_total
    limits = [x for x in (rules.max_loan, rules.loan_multiple_of_savings * savings) if x]
    if rules.loan_multiple_of_savings and not savings:
        limits.append(0)
    return min(limits) if limits else None


def _monthly_due(session: Session, row: LoanRequest, day: date) -> int | None:
    """This loan's largest monthly instalment on the bylaws' terms, plus what her loans already ask in
    the coming month. None when the terms cannot make a schedule."""
    rules = bylaws_on(session, row.group_id, day).rules
    try:
        schedule = make_schedule(row.amount, member_rate(rules.loan_interest_percent_per_month),
                                 months=row.period_months, starts_on=day, method=rules.loan_interest_method,
                                 frequency="monthly",
                                 moratorium_months=min(rules.loan_moratorium_months, row.period_months - 1))
    except (TypeError, ValueError):
        return None
    new = max(i.principal + i.interest for i in schedule)
    month = day + timedelta(days=31)
    already = sum(s.unpaid for state in member_loans(session, row.group_id, row.member_id, day).loans
                  for s in state.live_slots() if day < s.due_on <= month)
    return new + already


def repayment_capacity(session: Session, row: LoanRequest, day: date) -> Check:
    """Can she repay from what her diary says she earns? Only with her consent (`income_for_loans`).
    The group hears the instalment as a share of her income, never the income itself."""
    from ..identity.consent import has_consent
    from ..livelihoods.diary import monthly_net
    from ..planner.readiness import rules as planner_rules

    key = "repayment_capacity"
    if not has_consent(session, row.member_id, "income_for_loans"):
        return Check(key, None, None, None, say("loan_check_capacity_no_consent"))
    rule = planner_rules()["repayment_capacity"]
    net, months = monthly_net(session, row.group_id, row.member_id, day)
    if months < rule["months_needed"]:
        return Check(key, None, None, None, say("loan_check_capacity_unknown") if not months
                     else say("loan_check_capacity_few_months", months=count_line(months),
                                      needed=count_line(rule["months_needed"])))
    due = _monthly_due(session, row, day)
    if due is None:
        return Check(key, None, None, None, say("loan_check_capacity_unknown"))
    share = rule["share_of_income_percent"]
    if net <= 0:
        return Check(key, False, None, share, say("loan_check_capacity_no_income"))
    percent = -(-due * 100 // net)                      # rounded up: never understated
    return Check(key, percent <= share, percent, share,
                 say("loan_check_capacity", percent=count_line(percent), limit=count_line(share)))


def appraise(session: Session, request_id: str, *, today: date) -> Appraisal:
    """`appraise`: what the rules say about this request, each said aloud. Saved on the request."""
    row = lapse_if_due(session, get_request(session, request_id), today)
    if row.status not in UNDECIDED:
        fail("not_undecided", "loan_request_not_open", 409)
    member = session.get(Member, row.member_id)
    rules = bylaws_on(session, row.group_id, today).rules
    position = position_of(session, row.group_id, row.member_id)
    checks: list[Check] = []

    months = _months_between(member.joined_on, today) if member.joined_on else None
    checks.append(Check("months_in_group", None, months, None,
                        say("loan_check_months", months=_months(months)) if months is not None
                        else say("loan_check_months_unknown")))
    held, present = attendance_of(session, row.group_id, row.member_id, today - timedelta(days=365), today)
    checks.append(Check("attendance", None, present, held, say("loan_check_attendance", present=_months(present),
                                                               held=_months(held))))
    checks.append(Check("savings", None, position.savings_total, None,
                        say("loan_check_savings", amount=position.savings_total)))
    late = member_overdue(session, row.group_id, row.member_id, today)
    checks.append(Check("overdue", late.amount == 0, late.amount, 0,
                        say("loan_check_overdue", amount=late.amount, days=_months(late.days_late)) if late.amount
                        else say("loan_check_no_overdue")))
    fund = group_totals(session, row.group_id).cash
    checks.append(Check("fund", row.amount <= fund, max(fund, 0), None,
                        say("loan_check_fund", fund=max(fund, 0))))
    limit = loan_limit(session, row.group_id, row.member_id, today)
    checks.append(Check("bylaw_limit", None if limit is None else row.amount <= limit, row.amount, limit,
                        say("loan_check_limit", limit=limit) if limit is not None else say("loan_check_no_limit")))
    checks.append(repayment_capacity(session, row, today))
    result = Appraisal(row.id, row.amount, checks)
    row.appraisal = canonical_json(result.as_dict()).decode("utf-8")
    row.status = APPRAISED
    session.add(row)
    session.flush()
    return result


# ---- The group decides ------------------------------------------------------------------------

def _count(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        fail("loan_tally", "loan_tally", 422)
    return value


def record_group_decision(session: Session, request_id: str, *, decision: str, yes: int, no: int, abstain: int = 0,
                          meeting: Meeting, today: date) -> tuple[LoanRequest, Line]:
    """`record_group_decision`: the group's yes or no in an open meeting, with the tally, read back
    to the group. Approved needs more yes than no; the appraisal comes first."""
    row = lapse_if_due(session, get_request(session, request_id), today)
    require_open(meeting)
    if meeting.group_id != row.group_id:
        fail("unknown_loan_request", "loan_request_unknown", 404)
    if row.status == LAPSED:
        fail("loan_request_lapsed", "loan_request_lapsed", 409)
    if row.status != APPRAISED:
        fail("needs_appraisal", "loan_needs_appraisal", 409)
    yes, no, abstain = _count(yes), _count(no), _count(abstain)
    if decision not in (APPROVED, DECLINED) or yes + no + abstain == 0 \
            or (decision == APPROVED) != (yes > no):
        fail("loan_tally", "loan_tally", 422)
    row.status, row.decision_meeting_id, row.decided_at = decision, meeting.id, now()
    row.votes_yes, row.votes_no, row.votes_abstain = yes, no, abstain
    session.add(row)
    session.flush()
    line = say(f"loan_decided_{decision}", name=_name(session.get(Member, row.member_id)), amount=row.amount,
               yes=_months(yes), no=_months(no))
    return row, line


def requests_of(session: Session, group_id: str, *, today: date, status: str | None = None) -> list[LoanRequest]:
    rows = list(session.exec(select(LoanRequest).where(LoanRequest.group_id == group_id)
                             .order_by(LoanRequest.created_at)).all())
    rows = [lapse_if_due(session, r, today) for r in rows]
    return [r for r in rows if status is None or r.status == status]


def requests_in_meeting(session: Session, group_id: str, meeting_id: str, day: date) -> list[LoanRequest]:
    """The loan requests a meeting saw: made on its day, or decided in it. Read only: nothing lapses here."""
    from ..ledger.dates import entry_day

    rows = session.exec(select(LoanRequest).where(LoanRequest.group_id == group_id)
                        .order_by(LoanRequest.created_at, LoanRequest.id)).all()
    return [r for r in rows if r.decision_meeting_id == meeting_id or
            (r.decision_meeting_id is None and entry_day(r.created_at) == day)]


def appraisal_of(row: LoanRequest) -> dict[str, Any] | None:
    return json.loads(row.appraisal) if row.appraisal else None


# ---- Micro Credit Plan ------------------------------------------------------------------------

@dataclass(frozen=True)
class PlanRow:
    member_id: str
    name: str
    amount: int
    purpose: str
    category: str
    period_months: int
    status: str
    request_id: str


def credit_plan(session: Session, group_id: str, *, today: date) -> dict[str, Any]:
    """`credit_plan`: the Micro Credit Plan: each member's need and purpose from her open requests,
    with totals by category, against what the group can lend now."""
    rows = []
    for r in requests_of(session, group_id, today=today):
        if r.status in OPEN:
            member = session.get(Member, r.member_id)
            rows.append(PlanRow(r.member_id, member.name_roman, r.amount, r.purpose, r.category, r.period_months,
                                r.status, r.id))
    by_category: dict[str, int] = {}
    for row in rows:
        by_category[row.category] = by_category.get(row.category, 0) + row.amount
    total = sum(r.amount for r in rows)
    fund = max(group_totals(session, group_id).cash, 0)
    return {"rows": [asdict(r) for r in rows], "by_category": by_category, "total": total, "fund_available": fund,
            "gap": max(total - fund, 0)}
