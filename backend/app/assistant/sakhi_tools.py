"""Sakhi's tools: every feature the agent may use, each a thin call into the module that owns it.

The sandbox, tool by tool:
- Each tool says who may use it (`need`): "own" (she has a member in the group: her own data
  only, never another member's), "read" (anyone in the group), "books" (office bearers, the
  bookkeeper and the CRP) or "any". The harness offers the model only the tools she may use, and
  checks again before running one.
- The group and her member come from her sign-in, never from the model. A name the model passes
  is looked up inside her own group only, and only by a "books" tool.
- Read tools run in a savepoint that is rolled back afterwards, so a read can change nothing.
- Draft tools write a draft row only (a goal, a diary entry, a loan request). It counts after her
  own "haan" through a route the model cannot call. Any amount in a draft must be a number our own
  parser heard in her words (rule 2): the model cannot make up an amount.
- No tool moves money, signs, approves or reads another group.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.phrases import Line, count_line, say
from ..identity import Person
from ..identity.roles import can
from ..ledger.positions import group_totals, position_of
from ..livelihoods import diary
from ..livelihoods.models import IN, OUT
from ..loans.repayment import member_loans, member_overdue
from ..loans.requests import read_back as loan_read_back, request_loan
from ..meetings.schedule import next_planned
from ..models import Group, Member
from ..planner import goals as goal_fns
from ..planner.models import GOAL_KINDS, Enrolment
from ..planner.readiness import fund_readiness, loan_readiness
from ..planner.schemes import all_schemes, explain_sip, match_schemes, scheme_rules
from ..registry.bylaws import bylaws_on
from ..registry.members import members_of, variants_by_member
from ..voice.parse.names import NameIndex, person_from_row

OWN, READ, RUN, BOOKS, ANY = "own", "read", "run", "books", "any"

# The places the phone can open. The phone sends the ones this person may use; anything else is refused.
PLACES = {
    "khata": "her savings and what she owes",
    "loan": "her running loans and next instalment",
    "loan_request": "ask the group for a new loan",
    "goals": "her savings goals (lakshya, gullak)",
    "schemes": "government schemes she may join (bima, pension, yojana)",
    "income": "her income and cost diary (kamaai, kharcha, dhandha)",
    "approvals": "proposals she must approve or sign",
    "scan": "scan a QR code to approve without internet",
    "privacy": "her consents and her data",
    "settings": "language, voice speed and text size",
    "call": "the app phones her and says her balance",
    "passbook": "her passbook as a PDF",
    "group": "the group's screens: meeting, members, books",
    "members": "the group's members (group phone)",
    "ledger": "the group's books (group phone)",
    "meeting": "start or continue today's meeting (group phone)",
    "attendance": "the meeting's haazri: who came and who did not (haazri, aayi, nahi aayi); the phone reads her sentence",
    "meeting_loan": "a member's loan request in the meeting (Sunita ko loan chahiye); the phone reads her sentence",
    "group_money": "the group's own money in the meeting: bank deposit or withdrawal, VO instalment, expense, grant",
    "turn": "a member's turn in the meeting to pay her savings and instalment (Sita ki baari)",
    "federation": "the VO's or CLF's view of its groups: alerts, CIF, seals (gram sangathan)",
    "help": "how to use the app",
}


class ToolRefused(Exception):
    """A tool said no; the code goes back to the model as data so it can tell her or ask again."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class SakhiCtx:
    session: Session
    person: Person
    group: Group
    member: Member | None          # her own member in this group, if she is one
    day: date
    question: str
    heard: Counter                 # numbers our parser found in her words
    places: list[str]              # what the phone can open for her
    settings: Any = None           # core.settings.Settings, for the meeting helper
    meeting_id: str | None = None  # the meeting on the group's screen, if any
    opened: dict[str, Any] | None = None
    pending: dict[str, Any] | None = None     # a draft waiting for her "haan"
    lines: list[Line] = field(default_factory=list)   # our own spoken lines, the fallback answer
    _index: NameIndex | None = None

    def may(self, need: str) -> bool:
        if need == ANY:
            return True
        if need == OWN:
            return self.member is not None
        action = {READ: "read_group", RUN: "run_meeting"}.get(need, "see_books")
        return can(self.session, self.person, action, self.group.id)

    def index(self) -> tuple[NameIndex, list[Member]]:
        members = [m for m in members_of(self.session, self.group.id) if m.left_on is None]
        if self._index is None:
            variants = variants_by_member(self.session, self.group.id)
            self._index = NameIndex(person_from_row(m, variants.get(m.id, ())) for m in members)
        return self._index, members

    def find(self, name: str) -> Member:
        index, members = self.index()
        person, _exact = index.resolve(name)
        found = next((m for m in members if person and m.id == person.id), None)
        if found is None:
            raise ToolRefused("member_not_found")
        return found

    def heard_amount(self, value: Any) -> int:
        """Rule 2's lock: an amount for a draft must be one our own parser heard her say."""
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ToolRefused("amount_missing")
        if value not in self.heard:
            raise ToolRefused("amount_not_said")
        return value


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    need: str
    run: Callable[[SakhiCtx, dict[str, Any]], dict[str, Any]]
    writes: bool = False            # a draft tool: its savepoint is kept, not rolled back
    commits: bool = False           # runs outside a savepoint (the meeting helper commits its own draft)

    def declaration(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _obj(props: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props or {}, "required": required or []}


INT = {"type": "integer"}
STR = {"type": "string"}


# ---- her own ----------------------------------------------------------------------------------

def _position(session: Session, group_id: str, member: Member, day: date) -> dict[str, Any]:
    p = position_of(session, group_id, member.id)
    late = member_overdue(session, group_id, member.id, day)
    return {"name": member.name_roman, "savings": dict(p.savings), "savings_total": p.savings_total,
            "loan_left": p.loan, "dividend": p.dividend, "overdue_amount": late.amount, "days_late": late.days_late}


def my_position(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    out = _position(ctx.session, ctx.group.id, ctx.member, ctx.day)
    ctx.lines.append(say("sakhi_position", savings=out["savings_total"], loan=out["loan_left"]))
    return out


def _loans(session: Session, group_id: str, member: Member, day: date) -> list[dict[str, Any]]:
    out = []
    for state in member_loans(session, group_id, member.id).loans:
        if state.outstanding <= 0:
            continue
        slots = [s for s in state.live_slots() if s.unpaid > 0]
        nxt = slots[0] if slots else None
        out.append({"loan_id": state.loan.id, "left": state.outstanding,
                    "next_due_on": nxt.due_on.isoformat() if nxt else None, "next_amount": nxt.unpaid if nxt else 0,
                    "instalments_left": len(slots)})
    return out


def my_loans(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    loans = _loans(ctx.session, ctx.group.id, ctx.member, ctx.day)
    late = member_overdue(ctx.session, ctx.group.id, ctx.member.id, ctx.day)
    total = sum(x["left"] for x in loans)
    ctx.lines.append(say("sakhi_loans", amount=total) if loans else say("sakhi_no_loan"))
    return {"loans": loans, "total_left": total, "overdue_amount": late.amount, "days_late": late.days_late}


def my_goals(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    progress = goal_fns.goal_progress(ctx.session, ctx.group.id, ctx.member.id, ctx.day)
    ctx.lines.extend(goal_fns.progress_line(p) for p in progress[:2])
    if not progress:
        ctx.lines.append(say("sakhi_no_goals"))
    return {"goals": [p.facts() for p in progress]}


def my_schemes(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    daughter = args.get("daughter_under_10")
    joined = {e.scheme for e in ctx.session.exec(select(Enrolment).where(
        Enrolment.member_id == ctx.member.id, Enrolment.status.in_(("applied", "active")))).all()}
    matches = match_schemes(ctx.member, ctx.day, joined=joined,
                            daughter_under_10=daughter if isinstance(daughter, bool) else None)
    ctx.lines.append(say("sakhi_schemes", count=count_line(len(matches))))
    return {"schemes": [m.facts() for m in matches], "note": "she may be eligible; the bank or office decides"}


def my_income(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    months = args.get("months") if isinstance(args.get("months"), int) else 12
    months = min(max(months, 1), 12)
    summary = diary.income_summary(ctx.session, ctx.group.id, ctx.member.id, ctx.day - timedelta(days=30 * months),
                                   ctx.day)
    lakh = diary.lakhpati_progress(ctx.session, ctx.group.id, ctx.member.id, ctx.day)
    names = {a.id: a.name or a.kind for a in diary.activities_of(ctx.session, ctx.group.id, ctx.member.id)}
    ctx.lines.append(say("sakhi_income", income=summary.income, costs=summary.costs))
    facts = summary.facts()
    facts["by_activity"] = {names.get(k, "other"): v for k, v in facts["by_activity"].items()}
    return {**facts, "lakhpati": lakh.facts()}


# ---- for anyone -------------------------------------------------------------------------------

def scheme_info(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    wanted = str(args.get("scheme", "")).strip().lower()
    if wanted not in all_schemes():
        return {"schemes": {k: s.name for k, s in all_schemes().items()}, "error": "unknown_scheme"}
    return scheme_rules(wanted).facts()


def sip(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    monthly, years = args.get("monthly"), args.get("years")
    if not isinstance(monthly, int) or not isinstance(years, int):
        raise ToolRefused("amount_missing")
    out = explain_sip(monthly, years)
    ctx.lines.append(say("sakhi_sip", monthly=out["monthly"], years=count_line(years),
                         low=out["low"], high=out["high"]))
    return {**out, "rules": "education only: no fund names, no promised return; markets can fall"}


def open_screen(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    place = str(args.get("place", ""))
    if place not in PLACES or (ctx.places and place not in ctx.places):
        raise ToolRefused("place_not_allowed")
    amount = args.get("amount")
    ctx.opened = {"place": place, "amount": amount if isinstance(amount, int) and amount in ctx.heard else None}
    return {"opened": place}


# ---- the group --------------------------------------------------------------------------------

def group_overview(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    totals = group_totals(ctx.session, ctx.group.id)
    _index, members = ctx.index()
    nxt = next_planned(ctx.session, ctx.group.id, ctx.day - timedelta(days=1))
    ctx.lines.append(say("sakhi_group", savings=totals.savings, cash=totals.cash))
    return {"group": ctx.group.name, "members": len(members), "savings": totals.savings, "loans_out": totals.loans_out,
            "cash": totals.cash, "earnings": totals.earnings, "next_meeting": nxt.isoformat() if nxt else None}


def federation_overview(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    """A VO's or CLF's groups in totals: no member's name or balance (federation.dashboard)."""
    from ..federation.dashboard import dashboard, summary_line
    from ..federation.scope import FEDERATION_KINDS, federation_session

    found = ctx.group if ctx.group.kind in FEDERATION_KINDS else next(
        (g for g in ctx.session.exec(select(Group).where(Group.kind.in_(FEDERATION_KINDS))  # type: ignore[attr-defined]
                                     .order_by(Group.name, Group.id)).all()
         if can(ctx.session, ctx.person, "see_books", g.id)), None)
    if found is None:
        raise ToolRefused("not_a_federation")
    with federation_session(ctx.session.get_bind(), found.id) as fs:
        d = dashboard(fs, fs.get(Group, found.id), ctx.day)
    ctx.lines.append(summary_line(d))
    keep = ("name", "members", "savings", "loans_out", "cash", "days_since_meeting", "unsealed_meetings",
            "late_borrowers", "overdue", "open_flags", "cif_outstanding", "panchasutra_ok")
    return {"name": d.name, "kind": d.kind, "totals": d.totals,
            "groups": [{k: getattr(g, k) for k in keep} | {"alerts": [a.rule for a in g.alerts]} for g in d.groups]}


def bank_loan_readiness(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    want = args.get("want") if isinstance(args.get("want"), int) and args.get("want", 0) > 0 else None
    r = loan_readiness(ctx.session, ctx.group, ctx.day, want)
    ctx.lines.append(say("sakhi_bank_loan", amount=r.likely))
    return r.facts()


def funds_readiness(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    return fund_readiness(ctx.session, ctx.group, ctx.day).facts()


def member_position(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    member = ctx.find(str(args.get("name", "")))
    out = _position(ctx.session, ctx.group.id, member, ctx.day)
    out["loans"] = _loans(ctx.session, ctx.group.id, member, ctx.day)
    return out


def who_is_late(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    _index, members = ctx.index()
    late = []
    for m in members:
        o = member_overdue(ctx.session, ctx.group.id, m.id, ctx.day)
        if o.days_late > 0:
            late.append({"name": m.name_roman, "days_late": o.days_late, "overdue_amount": o.amount})
    late.sort(key=lambda x: -x["days_late"])
    return {"late": late[:20], "count": len(late)}


# ---- drafts: written, never kept without her "haan" ------------------------------------------

def _target(args: dict, day: date) -> date:
    raw = args.get("target_date")
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw)
        except ValueError as exc:
            raise ToolRefused("bad_date") from exc
    years, months = args.get("years"), args.get("months")
    if isinstance(years, int) and years > 0:
        return date(day.year + years, day.month, min(day.day, 28))
    if isinstance(months, int) and months > 0:
        m = day.month - 1 + months
        return date(day.year + m // 12, m % 12 + 1, min(day.day, 28))
    raise ToolRefused("date_missing")


def draft_goal(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    amount = ctx.heard_amount(args.get("amount"))
    kind = args.get("kind") if args.get("kind") in GOAL_KINDS else "other"
    goal = goal_fns.draft_goal(ctx.session, group_id=ctx.group.id, member_id=ctx.member.id, kind=kind, amount=amount,
                               target_date=_target(args, ctx.day), title=str(args.get("title", "")),
                               utterance=ctx.question, created_by=ctx.person.id, day=ctx.day)
    line = goal_fns.read_back(ctx.session, goal, ctx.day)
    ctx.pending = {"kind": "goal", "id": goal.id, "speak": line.speak, "show": line.show}
    plan = goal_fns.goal_plan(ctx.session, goal, ctx.day)
    return {"draft": "goal", "amount": amount, "target_date": goal.target_date.isoformat(),
            "per_meeting": plan.per_meeting, "meetings_left": plan.meetings_left, "saved": False,
            "next": "she must say haan to keep it"}


def draft_income(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    amount = ctx.heard_amount(args.get("amount"))
    direction = OUT if args.get("direction") == OUT else IN
    days_ago = args.get("days_ago") if isinstance(args.get("days_ago"), int) else 0
    row = diary.log_income(ctx.session, group_id=ctx.group.id, member_id=ctx.member.id, direction=direction,
                           amount=amount, day_of=ctx.day - timedelta(days=min(max(days_ago, 0), 365)),
                           activity_id=None, note=str(args.get("note", "")), utterance=ctx.question,
                           created_by=ctx.person.id, day=ctx.day)
    line = diary.read_back(row)
    ctx.pending = {"kind": "income", "id": row.id, "speak": line.speak, "show": line.show}
    return {"draft": "income", "amount": amount, "direction": direction, "saved": False,
            "next": "she must say haan to keep it"}


def draft_loan_request(ctx: SakhiCtx, args: dict) -> dict[str, Any]:
    amount = ctx.heard_amount(args.get("amount"))
    rules = bylaws_on(ctx.session, ctx.group.id, ctx.day).rules
    months = args.get("months") if isinstance(args.get("months"), int) and 0 < args["months"] <= 60 \
        else rules.loan_period_months
    row = request_loan(ctx.session, ctx.group.id, ctx.member.id, amount=amount,
                       purpose=str(args.get("purpose", "") or "-")[:80], period_months=months,
                       utterance=ctx.question, requested_by=ctx.person.id, today=ctx.day)
    line = loan_read_back(ctx.session, row)
    ctx.pending = {"kind": "loan_request", "id": row.id, "speak": line.speak, "show": line.show}
    return {"draft": "loan_request", "amount": amount, "months": months, "saved": False,
            "next": "she must say haan; then the group decides in its meeting"}


def meeting_helper(ctx: SakhiCtx, _args: dict) -> dict[str, Any]:
    """The meeting's own assistant (assistant/service.py): today's money, who has not paid, a member's
    balance, the notes, and a loan, withdrawal or deposit from the group's fund drafted as a proposal.
    It hears her own words, never the model's, so any amount is one she said."""
    from .service import ask
    r = ask(ctx.session, ctx.settings, ctx.question, [], ctx.meeting_id, None, requested_by=ctx.person.id)
    line = r.answer.line
    ctx.lines.append(line)
    if r.answer.pending_action:
        ctx.pending = {"kind": "fund_action", "id": r.answer.pending_action["id"], "speak": line.speak,
                       "show": line.show}
    return {"answer": line.show, "tool": r.answer.tool, "data": r.answer.data,
            "draft": bool(r.answer.pending_action)}


TOOLS: dict[str, Tool] = {t.name: t for t in (
    Tool("open_screen", "Open a screen of the app for her. Use when she asks to open, show or go to something.",
         _obj({"place": {"type": "string", "enum": list(PLACES)}, "amount": INT}, ["place"]), ANY, open_screen),
    Tool("my_position", "Her own savings by type, loan left, dividend and anything overdue.", _obj(), OWN, my_position),
    Tool("my_loans", "Her own running loans: amount left, next instalment date and amount, days late.", _obj(), OWN,
         my_loans),
    Tool("my_goals", "Her savings goals with saved, still needed, amount per meeting and whether on track.", _obj(),
         OWN, my_goals),
    Tool("my_schemes", "Government schemes she may be able to join, from her age and what she has shared.",
         _obj({"daughter_under_10": {"type": "boolean"}}), OWN, my_schemes),
    Tool("my_income", "Her income and cost diary: totals, by activity, and her Lakhpati Didi progress.",
         _obj({"months": INT}), OWN, my_income),
    Tool("scheme_info", "One scheme's facts: who can join, cost, dates, benefit, documents, where to apply.",
         _obj({"scheme": {"type": "string", "enum": sorted(all_schemes())}}, ["scheme"]), ANY, scheme_info),
    Tool("explain_sip", "What a monthly SIP might grow to over some years, as a low-to-high range. Education only.",
         _obj({"monthly": INT, "years": INT}, ["monthly", "years"]), ANY, sip),
    Tool("group_overview", "The group's totals: members, savings, loans out, cash, earnings, next meeting.", _obj(),
         READ, group_overview),
    Tool("bank_loan_readiness", "The group's next bank loan: likely size from its savings, and for an amount she "
         "names, how much more each member should save per meeting. An estimate; the bank decides.",
         _obj({"want": INT}), READ, bank_loan_readiness),
    Tool("fund_readiness", "Panchasutra checks and readiness for the revolving fund and community investment fund.",
         _obj(), READ, funds_readiness),
    Tool("member_position", "One member's savings, loans and overdue, by name (office bearers and bookkeeper).",
         _obj({"name": STR}, ["name"]), BOOKS, member_position),
    Tool("who_is_late", "Members with late loan instalments, most late first.", _obj(), BOOKS, who_is_late),
    Tool("federation_overview", "For a VO or CLF: each group under it in totals (members, savings, loans, overdue, "
         "days since its last meeting, unsealed meetings, CIF owed) and its alerts.", _obj(), ANY,
         federation_overview),   # checks itself: her VO or CLF where she may see the books
    Tool("meeting_helper", "Today's meeting: money collected today, who has not paid, a member's balance, the "
         "meeting notes and summary, and a loan, withdrawal or deposit from the group fund for a member (drafted "
         "for her haan, then the office bearers sign). It hears her own words.", _obj(), RUN, meeting_helper,
         commits=True),
    Tool("draft_goal", "Draft a savings goal from her words; it is read back and kept only after her haan. The "
         "amount must be the number she said.",
         _obj({"kind": {"type": "string", "enum": list(GOAL_KINDS)}, "title": STR, "amount": INT,
               "target_date": {"type": "string", "description": "YYYY-MM-DD"}, "years": INT, "months": INT},
              ["kind", "amount"]), OWN, draft_goal, writes=True),
    Tool("draft_income", "Draft an income or cost entry in her diary; kept only after her haan. The amount must "
         "be the number she said.",
         _obj({"direction": {"type": "string", "enum": [IN, OUT]}, "amount": INT, "note": STR, "days_ago": INT},
              ["direction", "amount"]), OWN, draft_income, writes=True),
    Tool("draft_loan_request", "Draft her request for a loan from the group; sent only after her haan, and the "
         "group decides. The amount must be the number she said.",
         _obj({"amount": INT, "purpose": STR, "months": INT}, ["amount"]), OWN, draft_loan_request, writes=True),
)}

