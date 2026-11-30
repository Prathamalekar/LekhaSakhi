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
from ..language.speak_numbers import Line, say, to_hindi_words
from ..ledger.engine import CONFIRMED, field_totals
from ..models import Attendance, Group, Meeting, Member, Transaction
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
    context_member_id: int | None = None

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
    member_id: int | None = None


def build_ctx(session: Session, meeting_id: int | None, context_member_id: int | None) -> Ctx | None:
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
    data = {"member": m.name_roman, "savings_total": m.savings_total, "loan_principal": m.loan_principal}
    if kind == "savings":
        line = say("balance_savings", name=name, amount=m.savings_total)
    elif kind == "loan":
        line = say("balance_loan", name=name, amount=m.loan_principal) if m.loan_principal else say("assistant_no_loan", name=name)
    else:
        line = say("assistant_balance_both", name=name, savings=m.savings_total, loan=m.loan_principal)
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
    savings = sum(m.savings_total for m in ctx.members)
    loans = sum(m.loan_principal for m in ctx.members)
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


def cannot_answer(ctx: Ctx, reason: str | None = None) -> Answer:
    return Answer(say("assistant_cannot"), "cannot_answer", {"reason": reason})


TOOLS: dict[str, Callable[..., Answer]] = {
    "member_balance": member_balance,
    "meeting_totals": meeting_totals,
    "member_paid_today": member_paid_today,
    "who_has_not_paid": who_has_not_paid,
    "group_overview": group_overview,
    "meeting_notes": meeting_notes,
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
    {"name": "cannot_answer", "description": "The question is not about this group's money, members or meeting notes",
     "parameters": {"type": "object", "properties": {"reason": {"type": "string"}}}},
]


def execute(ctx: Ctx, tool: str, args: dict[str, Any]) -> Answer:
    """Run a tool with only the arguments it accepts. Unknown tools become cannot_answer."""
    fn = TOOLS.get(tool, cannot_answer)
    allowed = {"member", "kind", "section", "reason"}
    clean = {k: v for k, v in (args or {}).items() if k in allowed and (isinstance(v, str) or v is None)}
    if tool == "member_balance" and clean.get("kind") not in ("savings", "loan", "both"):
        clean["kind"] = "both"
    if tool == "meeting_notes" and clean.get("section") not in SECTIONS:
        clean["section"] = "all"
    try:
        return fn(ctx, **{k: v for k, v in clean.items() if k in fn.__code__.co_varnames})
    except TypeError:
        return cannot_answer(ctx, "bad arguments")
