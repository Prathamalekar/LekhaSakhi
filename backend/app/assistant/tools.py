"""The assistant's tools: read-only, deterministic, over the ledger and the notes.

Each tool returns the exact sentence to speak, built by our code from phrases_hi.json and
speak_numbers.py. The model (when used at all) only chooses a tool and a member name; it never
sees a balance and never says a rupee. That keeps "AI never touches money" true for answers too.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlmodel import Session, select

from ..language.names import NameIndex, person_from_row
from ..core.phrases import Line, say
from ..language.speak_numbers import to_hindi_words
from ..ledger.engine import CONFIRMED, DEPOSIT, LOAN, WITHDRAWAL, Balance, field_totals, plan_fund_action
from ..ledger.positions import group_totals, position_of
from ..ledger.postings import fund_action_lines, post
from ..models import Action, Attendance, Group, Meeting, Member, Transaction
from ..ledger.engine import Entry
from ..notes import builder as notes_builder
from ..notes.readback import ORDER, _items, _numbered
from ..notes.schema import MeetingNotes

SECTIONS = ("decisions", "loan_requests", "issues", "action_items", "next_meeting", "all")


@dataclass
class Ctx:
    session: Session
    group: Group
    members: list[Member]
    meeting: Meeting | None           # the meeting in focus: the one given, else the open one, else the latest
    index: NameIndex
    context_member_id: str | None = None
    summarizer: Any = None            # assistant.summarizer.Summarizer, or None (no key): template summary
    notes_used: list[str] = field(default_factory=list)

    def khata(self):
        from ..routes.common import group_khata
        return group_khata(self.session, self.group)

    def balance(self, member: Member) -> Balance:
        """Her savings and loan, from the ledger (read fresh: an approval may just have moved money)."""
        position = position_of(self.session, self.group.id, member.id)
        return Balance(position.savings_total, position.loan)

    def person(self, member: Member) -> tuple[str, str]:
        return person_from_row(member).name_devanagari, member.name_roman

    def find(self, name: str | None) -> Member | None:
        if name:
            person, _exact = self.index.resolve(name)
            if person:
                return next((m for m in self.members if m.id == person.id), None)
        return None


@dataclass
class Answer:
    line: Line
    tool: str
    args: dict[str, Any]
    data: dict[str, Any] = field(default_factory=dict)
    member_id: str | None = None
    pending_action: dict[str, Any] | None = None    # a loan/withdrawal/deposit waiting for "haan"


def build_ctx(session: Session, meeting_id: str | None, context_member_id: str | None) -> Ctx | None:
    group = session.exec(select(Group)).first()
    if group is None:
        return None
    members = list(session.exec(select(Member).where(Member.group_id == group.id).order_by(Member.id)).all())
    meeting = session.get(Meeting, meeting_id) if meeting_id else None
    if meeting is None:
        meeting = (session.exec(select(Meeting).where(Meeting.group_id == group.id, Meeting.status == "open")).first()
                   or session.exec(select(Meeting).where(Meeting.group_id == group.id).order_by(Meeting.id.desc())).first())
    return Ctx(session, group, members, meeting, NameIndex(person_from_row(m) for m in members), context_member_id)


def _count(n: int) -> Line:
    """Counts are not money: Hindi words to speak, plain digits to show."""
    return Line(to_hindi_words(n), str(n))


def _confirmed(ctx: Ctx) -> list[Transaction]:
    if ctx.meeting is None:
        return []
    return list(ctx.session.exec(select(Transaction).where(Transaction.meeting_id == ctx.meeting.id,
                                                           Transaction.status == CONFIRMED)).all())


def _member_or_ask(ctx: Ctx, name: str | None, tool: str, args: dict) -> Member | Answer:
    member = ctx.find(name) or (next((m for m in ctx.members if m.id == ctx.context_member_id), None) if not name else None)
    if member is None:
        return Answer(say("assistant_unknown_member"), tool, args, {"heard_name": name})
    return member


# ---- tools ------------------------------------------------------------------------------------

def member_balance(ctx: Ctx, member: str | None = None, kind: str = "both") -> Answer:
    args = {"member": member, "kind": kind}
    m = _member_or_ask(ctx, member, "member_balance", args)
    if isinstance(m, Answer):
        return m
    name = ctx.person(m)
    b = ctx.balance(m)
    data = {"member": m.name_roman, "savings_total": b.savings_total, "loan_principal": b.loan_principal}
    if kind == "savings":
        line = say("balance_savings", name=name, amount=b.savings_total)
    elif kind == "loan":
        line = say("balance_loan", name=name, amount=b.loan_principal) if b.loan_principal else say("assistant_no_loan", name=name)
    else:
        line = say("assistant_balance_both", name=name, savings=b.savings_total, loan=b.loan_principal)
    return Answer(line, "member_balance", args, data, m.id)


def meeting_totals(ctx: Ctx) -> Answer:
    if ctx.meeting is None:
        return Answer(say("assistant_no_meeting"), "meeting_totals", {})
    rows = _confirmed(ctx)
    totals = field_totals([Entry(r.type, r.amount, r.status, r.member_id) for r in rows], status=CONFIRMED)
    paid = len({r.member_id for r in rows})
    total = sum(r.amount for r in rows)
    data = {"meeting_id": ctx.meeting.id, "date": ctx.meeting.date.isoformat(), "members_paid": paid, **totals, "total": total}
    if not rows:
        return Answer(say("assistant_totals_none"), "meeting_totals", {}, data)
    line = say("assistant_totals", count=_count(paid), savings=totals["savings"], repayment=totals["repayment"], total=total)
    return Answer(line, "meeting_totals", {}, data)


def member_paid_today(ctx: Ctx, member: str | None = None) -> Answer:
    args = {"member": member}
    m = _member_or_ask(ctx, member, "member_paid_today", args)
    if isinstance(m, Answer):
        return m
    if ctx.meeting is None:
        return Answer(say("assistant_no_meeting"), "member_paid_today", args, member_id=m.id)
    rows = [r for r in _confirmed(ctx) if r.member_id == m.id]
    totals = field_totals([Entry(r.type, r.amount, r.status, r.member_id) for r in rows], status=CONFIRMED)
    if not rows:
        return Answer(say("assistant_not_paid_today", name=ctx.person(m)), "member_paid_today", args, {"paid": False}, m.id)
    line = say("assistant_paid_today", name=ctx.person(m), savings=totals["savings"], repayment=totals["repayment"])
    return Answer(line, "member_paid_today", args, {"paid": True, **totals}, m.id)


def who_has_not_paid(ctx: Ctx) -> Answer:
    if ctx.meeting is None:
        return Answer(say("assistant_no_meeting"), "who_has_not_paid", {})
    paid = {r.member_id for r in _confirmed(ctx)}
    marks = {a.member_id: a.present for a in ctx.session.exec(select(Attendance).where(Attendance.meeting_id == ctx.meeting.id)).all()}
    present = [m for m in ctx.members if marks.get(m.id, not marks)]
    waiting = [m for m in present if m.id not in paid]
    if not waiting:
        return Answer(say("assistant_all_paid"), "who_has_not_paid", {}, {"waiting": []})
    names = Line(", ".join(ctx.person(m)[0] for m in waiting), ", ".join(m.name_roman for m in waiting))
    return Answer(say("assistant_unpaid", names=names), "who_has_not_paid", {}, {"waiting": [m.name_roman for m in waiting]})


def group_overview(ctx: Ctx) -> Answer:
    totals = group_totals(ctx.session, ctx.group.id)
    savings, loans = totals.savings, totals.loans_out
    line = say("assistant_group", count=_count(len(ctx.members)), savings=savings, loan=loans)
    return Answer(line, "group_overview", {}, {"members": len(ctx.members), "savings": savings, "loans": loans})


def meeting_notes(ctx: Ctx, section: str = "all") -> Answer:
    args = {"section": section}
    row = notes_builder.latest(ctx.session, ctx.meeting.id) if ctx.meeting else None
    if row is None:
        # Nothing for this meeting yet: use the most recent meeting that has notes.
        from ..models import MeetingNotes as NotesRow
        row = ctx.session.exec(select(NotesRow).order_by(NotesRow.id.desc())).first()
    if row is None:
        return Answer(say("assistant_no_notes"), "meeting_notes", args)
    notes = MeetingNotes.model_validate_json(row.notes_json)
    names = {m.name_roman: ctx.person(m) for m in ctx.members}
    keys = [k for k in ORDER if k != "discussion"] if section == "all" else [section]
    parts: list[Line] = []
    for key in keys:
        items = _items(notes, key, names)
        if items:
            parts.append(_numbered(say(f"notes_heading_{key}"), [it for _, it in items], question=False))
        if section == "all" and len(parts) == 3:
            break
    if not parts:
        return Answer(say("assistant_notes_empty"), "meeting_notes", args, {"notes_version": row.version})
    line = Line(" ".join(p.speak for p in parts), " ".join(p.show for p in parts))
    return Answer(line, "meeting_notes", args, {"notes_version": row.version, "status": row.status, "date": notes.date})


def group_fund(ctx: Ctx) -> Answer:
    k = ctx.khata()
    line = say("assistant_fund", savings=k.savings, earnings=k.earnings, loans=k.loans_out, fund=max(k.available, 0))
    return Answer(line, "group_fund", {}, {"savings": k.savings, "earnings": k.earnings, "loans_out": k.loans_out,
                                            "available": k.available})


# ---- Fund actions: proposed here, applied only after "haan" (apply_action) --------------------

KIND_OF_TOOL = {"propose_loan": LOAN, "propose_withdrawal": WITHDRAWAL, "propose_deposit": DEPOSIT}


def _refusal(plan, name, member) -> Line:
    if "above_max" in plan.problems or "zero_amount" in plan.problems:
        return say("action_too_big") if "above_max" in plan.problems else say("action_need_amount")
    if "not_enough_savings" in plan.problems:
        return say("action_not_enough_savings", name=name, savings=plan.balance_before.savings_total)
    return say("action_not_enough_fund", fund=max(plan.fund_before, 0), amount=plan.amount)


def propose_action(ctx: Ctx, tool: str, member: str | None, amount: int | None, question: str) -> Answer:
    """Read the action back and park it as pending. Nothing changes until "haan"."""
    args = {"member": member, "amount": amount}
    m = _member_or_ask(ctx, member, tool, args)
    if isinstance(m, Answer):
        return m
    if amount is None:
        return Answer(say("action_need_amount"), tool, args, member_id=m.id)
    kind = KIND_OF_TOOL[tool]
    plan = plan_fund_action(kind, amount, ctx.balance(m), ctx.khata().available)
    name = ctx.person(m)
    if plan.problems:
        return Answer(_refusal(plan, name, m), tool, args, {"problems": plan.problems}, m.id)
    after = plan.balance_after.loan_principal if kind == LOAN else plan.balance_after.savings_total
    if kind == LOAN:
        line = say("action_loan_confirm", name=name, amount=amount, fund=max(plan.fund_before, 0), after=max(plan.fund_after, 0))
    else:
        line = say(f"action_{kind}_confirm", name=name, amount=amount, after=after, fund_after=max(plan.fund_after, 0))
    action = Action(meeting_id=ctx.meeting.id if ctx.meeting and ctx.meeting.status == "open" else None,
                    member_id=m.id, kind=kind, amount=amount, question=question[:500])
    ctx.session.add(action)
    ctx.session.flush()
    pending = {"id": action.id, "kind": kind, "member_id": m.id, "member": m.name_roman, "amount": amount,
               "fund_before": plan.fund_before, "fund_after": plan.fund_after,
               "savings_after": plan.balance_after.savings_total, "loan_after": plan.balance_after.loan_principal,
               "warnings": plan.warnings}
    return Answer(line, tool, args, {"warnings": plan.warnings}, m.id, pending)


def apply_action(ctx: Ctx, action: Action) -> tuple[Line, bool]:
    """After "haan": check again with today's balances, then move the money. The ledger does the maths.
    Returns (sentence to speak, whether the money moved)."""
    m = ctx.session.get(Member, action.member_id)
    plan = plan_fund_action(action.kind, action.amount, ctx.balance(m), ctx.khata().available)
    name = ctx.person(m)
    if plan.problems:
        return _refusal(plan, name, m), False
    post(ctx.session, ctx.group.id, fund_action_lines(action.kind, m.id, action.amount), key=f"action:{action.id}",
         kind=action.kind, created_by="assistant", member_id=m.id, meeting_id=action.meeting_id)
    after = plan.balance_after
    if action.kind == LOAN:
        return say("action_loan_done", name=name, amount=action.amount, loan=after.loan_principal, fund=max(plan.fund_after, 0)), True
    return say(f"action_{action.kind}_done", name=name, amount=action.amount, savings=after.savings_total, fund=max(plan.fund_after, 0)), True


def meeting_summary(ctx: Ctx, question: str | None = None) -> Answer:
    """A summary, or any open question about the meeting. Our code says attendance and money exactly;
    Gemini (if there's a key) answers from the notes JSON without the ledger figures."""
    from ..models import MeetingNotes as NotesRow
    from ..notes.checker import Checker
    from ..notes.readback import MONTHS_HI, MONTHS_EN
    from datetime import date as Date
    from .summarizer import cached_answer
    from ..notes.gemini_client import DraftError

    args = {"question": question}
    row = notes_builder.latest(ctx.session, ctx.meeting.id) if ctx.meeting else None
    row = row or ctx.session.exec(select(NotesRow).order_by(NotesRow.id.desc())).first()
    if row is None:
        return Answer(say("assistant_no_notes"), "meeting_summary", args)
    notes = MeetingNotes.model_validate_json(row.notes_json)
    names = {m.name_roman: ctx.person(m) for m in ctx.members}
    d = Date.fromisoformat(notes.date)
    when = Line(f"{to_hindi_words(d.day)} {MONTHS_HI[d.month - 1]}", f"{d.day} {MONTHS_EN[d.month - 1]}")
    intro = say("assistant_summary_intro", date=when, count=_count(len(notes.attendance.present)))
    from ..notes.readback import script
    money = script(notes, names)["money"]                      # exact figures from the ledger part
    lead = Line(f"{intro.speak} {money['speak']}", f"{intro.show} {money['show']}")

    body: Line | None = None
    data: dict[str, Any] = {"notes_version": row.version, "status": row.status, "date": notes.date}
    if ctx.summarizer is not None:
        try:
            hi, roman, model = cached_answer(ctx.summarizer, (row.meeting_id, row.version, (question or "").strip().lower()),
                                             notes.model_dump(), question or "इस बैठक का सारांश बताइए")
            checker = Checker([], d, {})
            # Never let a model's sentence state a payment: drop any that does, keep readable Hindi only.
            kept_hi = [s for s in hi.replace("|", "।").split("।") if s.strip() and not checker.money_fact(s)]
            kept_ro = [s for s in roman.split(".") if s.strip() and not checker.money_fact(s)]
            text_hi = checker.readable_hi("। ".join(x.strip() for x in kept_hi))
            if text_hi:
                body = Line(text_hi.rstrip("।") + "।", ". ".join(x.strip() for x in kept_ro).rstrip(".") + ".")
                data["model"] = model
            if len(kept_hi) < len([s for s in hi.split("।") if s.strip()]):
                ctx.notes_used.append("summary_money_sentence_removed")
        except DraftError as exc:
            ctx.notes_used.append(f"gemini_{exc.kind}")
    if body is None:                                           # no key, or Gemini failed: our own summary
        parts = [_numbered(say(f"notes_heading_{k}"), [it for _, it in items], question=False)
                 for k in ORDER if k != "discussion" and (items := _items(notes, k, names))][:3]
        body = (Line(" ".join(p.speak for p in parts), " ".join(p.show for p in parts)) if parts
                else say("assistant_summary_nothing_more"))
    return Answer(Line(f"{lead.speak} {body.speak}", f"{lead.show} {body.show}"), "meeting_summary", args, data)


def cannot_answer(ctx: Ctx, reason: str | None = None) -> Answer:
    return Answer(say("assistant_cannot"), "cannot_answer", {"reason": reason})


TOOLS: dict[str, Callable[..., Answer]] = {
    "member_balance": member_balance,
    "meeting_totals": meeting_totals,
    "member_paid_today": member_paid_today,
    "who_has_not_paid": who_has_not_paid,
    "group_overview": group_overview,
    "meeting_notes": meeting_notes,
    "group_fund": group_fund,
    "meeting_summary": meeting_summary,
    "cannot_answer": cannot_answer,
}

# Short JSON-Schema declarations for Gemini function calling: names and a few words each, so the
# request stays small. The model only picks one of these; our code runs it.
DECLARATIONS: list[dict[str, Any]] = [
    {"name": "member_balance", "description": "A member's total savings and/or outstanding loan",
     "parameters": {"type": "object", "properties": {
         "member": {"type": "string", "description": "Member name exactly as in the member list"},
         "kind": {"type": "string", "enum": ["savings", "loan", "both"]}}, "required": ["member", "kind"]}},
    {"name": "meeting_totals", "description": "Money collected so far in this meeting",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "member_paid_today", "description": "What one member paid in this meeting",
     "parameters": {"type": "object", "properties": {
         "member": {"type": "string", "description": "Member name exactly as in the member list"}}, "required": ["member"]}},
    {"name": "who_has_not_paid", "description": "Present members who have not paid yet in this meeting",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "group_overview", "description": "Number of members, total savings and total loans of the group",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "meeting_notes", "description": "Decisions, loan requests, issues, action items or next meeting from the meeting notes",
     "parameters": {"type": "object", "properties": {
         "section": {"type": "string", "enum": list(SECTIONS)}}, "required": ["section"]}},
    {"name": "meeting_summary", "description": "Summarise the meeting, or answer an open question about what was discussed or decided",
     "parameters": {"type": "object", "properties": {
         "question": {"type": "string", "description": "The question, as asked"}}, "required": ["question"]}},
    {"name": "group_fund", "description": "How much money is in the group fund (samooh ka khaata)",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "propose_loan", "description": "Give a member a loan from the group fund (the amount is read from the words by the app)",
     "parameters": {"type": "object", "properties": {
         "member": {"type": "string", "description": "Member name exactly as in the member list"}}, "required": ["member"]}},
    {"name": "propose_withdrawal", "description": "Give a member back some of her savings",
     "parameters": {"type": "object", "properties": {
         "member": {"type": "string", "description": "Member name exactly as in the member list"}}, "required": ["member"]}},
    {"name": "propose_deposit", "description": "Add money to a member's savings",
     "parameters": {"type": "object", "properties": {
         "member": {"type": "string", "description": "Member name exactly as in the member list"}}, "required": ["member"]}},
    {"name": "cannot_answer", "description": "The question is not about this group's money, members or meeting notes",
     "parameters": {"type": "object", "properties": {"reason": {"type": "string"}}}},
]


def execute(ctx: Ctx, tool: str, args: dict[str, Any]) -> Answer:
    """Run a tool with only the arguments it accepts. Unknown tools become cannot_answer."""
    fn = TOOLS.get(tool, cannot_answer)
    allowed = {"member", "kind", "section", "reason", "question"}
    clean = {k: v for k, v in (args or {}).items() if k in allowed and (isinstance(v, str) or v is None)}
    if tool == "member_balance" and clean.get("kind") not in ("savings", "loan", "both"):
        clean["kind"] = "both"
    if tool == "meeting_notes" and clean.get("section") not in SECTIONS:
        clean["section"] = "all"
    try:
        return fn(ctx, **{k: v for k, v in clean.items() if k in fn.__code__.co_varnames})
    except TypeError:
        return cannot_answer(ctx, "bad arguments")
