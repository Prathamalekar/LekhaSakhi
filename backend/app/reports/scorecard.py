"""`grading_scorecard`: how a bank would likely grade the group before a loan, from its own books.

Each item of the bank's grading (planner/rules.yaml `bank_grading`, after NABARD's critical rating
index) gets its value, its points and, when it falls short, what to fix before the bank visit. It is
an estimate, said as one: the bank grades with its own form.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlmodel import Session

from ..core.phrases import Line, count_line, say
from ..ledger.positions import group_totals, meetings_with_savings
from ..ledger.seals import last_seal
from ..loans.repayment import loans_of, member_overdue
from ..meetings.attendance import present_ids
from ..meetings.models import Meeting
from ..meetings.schedule import HELD, MISSED, plan_meetings
from ..models import Group
from ..planner.readiness import group_age_months, rules
from ..registry.bank_accounts import accounts_of
from ..registry.bylaws import history
from ..registry.members import members_of

GOOD, SOME, FIX, UNKNOWN = "good", "some", "fix", "unknown"


@dataclass(frozen=True)
class Item:
    name: str                   # size, meetings, attendance, savings, lending, repayment, books, age, bank_account
    value: Any                  # the measure from the books (a share, a count, days or months); None when unknown
    points: int
    out_of: int
    status: str                 # good | some | fix | unknown


@dataclass(frozen=True)
class Scorecard:
    on: date
    months: int
    items: list[Item]
    points: int
    out_of: int
    grade: str                  # A | B | C

    @property
    def to_fix(self) -> list[Item]:
        """What to fix first: the items losing most points."""
        short = [i for i in self.items if i.status != GOOD]
        return sorted(short, key=lambda i: i.points - i.out_of)

    def line(self) -> Line:
        if not self.to_fix:
            return say("scorecard_all_good", grade=_grade(self.grade), points=count_line(self.points))
        return say("scorecard_summary", grade=_grade(self.grade), points=count_line(self.points),
                   fix=say(f"scorecard_fix_{self.to_fix[0].name}"))

    def facts(self) -> dict[str, Any]:
        return {"on": self.on.isoformat(), "months": self.months, "grade": self.grade, "points": self.points,
                "out_of": self.out_of, "estimate": True,
                "items": [{"name": i.name, "value": i.value, "points": i.points, "out_of": i.out_of,
                           "status": i.status} for i in self.items]}


def _grade(grade: str) -> Line:
    return Line(grade, grade)


def _band(value: float | int | None, rule: dict[str, Any], *, lower_is_better: bool = False) -> tuple[int, str]:
    if value is None:
        return 0, UNKNOWN
    full, half, out_of = rule["full"], rule["half"], rule["out_of"]
    beats = (lambda v, bar: v <= bar) if lower_is_better else (lambda v, bar: v >= bar)
    if beats(value, full):
        return out_of, GOOD
    if beats(value, half):
        return out_of // 2, SOME
    return 0, FIX


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 2) if whole else None


def on_roll(members, day: date) -> int:
    """Members on the roll on a day: joined by then and not yet left."""
    return sum(1 for m in members
               if (m.joined_on is None or m.joined_on <= day) and (m.left_on is None or m.left_on > day))


def grading_scorecard(session: Session, group: Group, day: date) -> Scorecard:
    """`grading_scorecard`: the bank's grading items from the books over the rules' window."""
    g = rules()["bank_grading"]
    items_rules = g["items"]
    start = day - timedelta(days=30 * g["months"])
    members = members_of(session, group.id)
    items: list[Item] = []

    size = on_roll(members, day)
    r = items_rules["size"]
    if r["members_min"] <= size <= r["members_max"]:
        items.append(Item("size", size, r["out_of"], r["out_of"], GOOD))
    elif r["half_min"] <= size < r["members_min"]:
        items.append(Item("size", size, r["out_of"] // 2, r["out_of"], SOME))
    else:
        items.append(Item("size", size, 0, r["out_of"], FIX))

    held_ids: list[str] = []
    meetings_share = None
    if history(session, group.id):
        plan = plan_meetings(session, group.id, start, day, today=day)
        held_ids = [m.meeting_id for m in plan if m.status == HELD and m.meeting_id]
        meetings_share = _share(len(held_ids), sum(1 for m in plan if m.status in (HELD, MISSED)))
    items.append(_item("meetings", meetings_share, items_rules["meetings"]))

    held = [session.get(Meeting, mid) for mid in held_ids]
    shares = [len(present_ids(session, m)) / n for m in held if m and (n := on_roll(members, m.date))]
    attendance = round(sum(shares) / len(shares), 2) if shares else None
    items.append(_item("attendance", attendance, items_rules["attendance"]))

    saved = meetings_with_savings(session, group.id, held_ids)
    items.append(_item("savings", _share(len(saved), len(held_ids)), items_rules["savings"]))

    totals = group_totals(session, group.id)
    lending = _share(totals.loans_out, totals.savings)
    items.append(_item("lending", lending, items_rules["lending"]))

    borrowers = {loan.member_id for loan in loans_of(session, group.id)}
    on_time = sum(1 for m in borrowers if member_overdue(session, group.id, m, day).days_late == 0)
    items.append(_item("repayment", _share(on_time, len(borrowers)), items_rules["repayment"]))

    seal = last_seal(session, group.id)
    days = None if seal is None else (day - seal.created_at.date()).days
    items.append(_item("books", days, items_rules["books"], lower_is_better=True))

    items.append(_item("age", group_age_months(session, group, day), items_rules["age"]))

    r = items_rules["bank_account"]
    has_account = bool(accounts_of(session, group.id))
    items.append(Item("bank_account", has_account, r["out_of"] if has_account else 0, r["out_of"],
                      GOOD if has_account else FIX))

    points, out_of = sum(i.points for i in items), sum(i.out_of for i in items)
    share = points / out_of
    grade = "A" if share >= g["grades"]["A"] else "B" if share >= g["grades"]["B"] else "C"
    return Scorecard(day, g["months"], items, points, out_of, grade)


def _item(name: str, value: float | int | None, rule: dict[str, Any], *, lower_is_better: bool = False) -> Item:
    points, status = _band(value, rule, lower_is_better=lower_is_better)
    return Item(name, value, points, rule["out_of"], status)


ITEM_LABEL = {"size": "Sadasya ginti", "meetings": "Niyamit baithak", "attendance": "Haaziri",
              "savings": "Niyamit bachat",
              "lending": "Andar ka len-den", "repayment": "Samay par wapasi", "books": "Hisaab taaza",
              "age": "Samooh ki umar", "bank_account": "Bank khaata"}


def scorecard_rows(card: Scorecard) -> list[list[object]]:
    """The scorecard as table rows for a PDF: item, value, points, what to do."""
    def shown(item: Item) -> str:
        v = item.value
        if v is None:
            return "pata nahi"
        if isinstance(v, bool):
            return "haan" if v else "nahi"
        if item.name in ("meetings", "attendance", "savings", "lending", "repayment"):
            return f"{round(v * 100)}%"
        return {"books": f"{v} din pehle", "age": f"{v} mahine", "size": f"{v}"}.get(item.name, str(v))
    return [[ITEM_LABEL[i.name], shown(i), f"{i.points} / {i.out_of}",
             "" if i.status == GOOD else say(f"scorecard_fix_{i.name}").show] for i in card.items]
