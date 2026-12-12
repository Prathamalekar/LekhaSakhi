"""`livelihood_plan`: a plan to grow her income. The AI drafts, she hears it and decides.

The steps come from the model when its key is set, else from the checked template for her kind of
work (`livelihood_step_<kind>_<n>` in the phrase file). Three locks keep the model away from money:

1. It sees her kind of work and her own words, nothing else: no balance, no loan, no name.
2. It writes only the steps' words. A step that mentions rupees, or a number above a small count
   that her own words do not hold, throws the whole draft away (the template is used instead).
3. The money in the plan is hers and the rules': the amount she said it needs, and the loan her
   bylaws allow today. It is read back, and kept only after her "haan"; nothing is applied for.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, Protocol

from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error, fail
from ..core.language import current
from ..core.money import rupees
from ..core.phrases import Line, count_line, phrases, say
from ..core.time import now
from ..models import Member
from ..voice.parse.normalize import tokenize
from ..voice.parse.numbers import find_numbers
from ..voice.providers.base import ProviderError
from .diary import MAX_ENTRY
from .models import ACTIVITY_KINDS, DRAFT, DROPPED, KEPT, Activity, LivelihoodPlan

MAX_WISH = 200
MAX_STEP = 160
MIN_STEPS, MAX_STEPS = 2, 5
SMALL_COUNT = 12                # "do bakri", "teen mahine": a count, not money
TEMPLATE_STEPS = 3
MONEY_WORDS = ("₹", "rupa", "rupe", "rupay", "रुपय", "रुपए", "रुपये", "rs.", "rs ", "पैसे", "paise", "byaaj", "ब्याज",
               "interest")
log = logging.getLogger("lekhasakhi.livelihoods")

LANGUAGE_NAME = {"hi": "Hindi", "mr": "Marathi"}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"steps": {"type": "array", "items": {
        "type": "object", "properties": {"speak": {"type": "string"}, "show": {"type": "string"}},
        "required": ["speak", "show"]}}},
    "required": ["steps"],
}
SYSTEM = (
    "You help a woman in a rural self-help group in India grow the income from her work. You get her kind "
    "of work and what she said she wants. Write {low} to {high} short, practical next steps she can take "
    "herself, in plain words for someone who may not read. Each step has 'speak': the step in {language}, "
    "in Devanagari script; and 'show': the same step in {language} written in Roman letters. Never write an "
    "amount of money, a price, a rate or interest; never promise a loan, a subsidy or a scheme; no names. "
    "At most one sentence per step."
)


class Drafter(Protocol):
    name: str

    def extract(self, system_instruction: str, contents: str, schema: dict[str, Any]) -> str: ...


def _numbers(text: str) -> set[int]:
    spans, _ = find_numbers(tokenize(text))
    return {s.value for s in spans}


def _clean_step(step: Any, allowed: set[int]) -> Line | None:
    if not isinstance(step, dict):
        return None
    speak, show = (" ".join(str(step.get(k) or "").split()) for k in ("speak", "show"))
    if not speak or not show or len(speak) > MAX_STEP or len(show) > MAX_STEP:
        return None
    if not any("ऀ" <= ch <= "ॿ" for ch in speak):
        return None                                  # she hears Devanagari, never Roman letters read out
    lowered = f"{speak} {show}".lower()
    if any(word in lowered for word in MONEY_WORDS):
        return None
    if any(n > SMALL_COUNT and n not in allowed for n in _numbers(speak) | _numbers(show)):
        return None
    return Line(speak, show)


def model_steps(drafter: Drafter | None, kind: str, wish: str) -> list[Line] | None:
    """The model's steps, or None (no model, it failed, or a step broke a lock)."""
    if drafter is None:
        return None
    lang = current()
    system = SYSTEM.format(low=MIN_STEPS, high=MAX_STEPS, language=LANGUAGE_NAME.get(lang, "Hindi"))
    try:
        raw = json.loads(drafter.extract(system, json.dumps({"work": kind, "her_words": wish}, ensure_ascii=False),
                                         SCHEMA))
    except ProviderError as exc:
        log.warning("livelihood_plan: the model failed (%s)", exc.kind)
        return None
    except (ValueError, TypeError) as exc:            # json.JSONDecodeError is a ValueError
        log.warning("livelihood_plan: draft refused (%s)", type(exc).__name__)
        return None
    items = raw.get("steps") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not MIN_STEPS <= len(items) <= MAX_STEPS:
        return None
    allowed = _numbers(wish)
    steps = [_clean_step(item, allowed) for item in items]
    if any(s is None for s in steps):
        log.warning("livelihood_plan: draft refused (a step broke a lock)")
        return None
    return [s for s in steps if s is not None]


def template_steps(kind: str) -> list[Line]:
    """The checked steps for her kind of work, from the phrase file."""
    use = kind if f"livelihood_step_{kind}_1" in phrases() else "other"     # Hindi: every language falls back to it
    return [say(f"livelihood_step_{use}_{n}") for n in range(1, TEMPLATE_STEPS + 1)]


def _protecting_schemes(member: Member, day: date) -> list[str]:
    """Insurance she may join, so a fall or a death does not end the income: ids, best first."""
    from ..planner.schemes import JOINED, match_schemes

    return [m.scheme.id for m in match_schemes(member, day)
            if m.status != JOINED and m.scheme.kind.endswith("insurance")]


def livelihood_plan(session: Session, member: Member, *, activity_id: str | None, kind: str | None, wish: str,
                    amount_needed: int | None, drafter: Drafter | None, day: date, created_by: str) -> LivelihoodPlan:
    """`livelihood_plan`: a draft for her, read back; kept only after her "haan"."""
    from ..loans.requests import loan_limit

    if activity_id is not None:
        activity = session.get(Activity, activity_id)
        if activity is None or activity.member_id != member.id:
            fail("unknown_activity", "activity_unknown", 404)
        kind = activity.kind
    if kind not in ACTIVITY_KINDS:
        fail("bad_activity", "activity_kind_unknown", 422)
    amount = amount_needed or 0
    try:
        rupees(amount, "amount needed", MAX_ENTRY)
    except (TypeError, ValueError):
        fail("bad_amount", "income_amount_bad", 422)
    words = " ".join((wish or "").split())[:MAX_WISH]
    steps = model_steps(drafter, kind, words)
    row = LivelihoodPlan(
        group_id=member.group_id, member_id=member.id, activity_id=activity_id, kind=kind, wish=words,
        amount_needed=amount, source="model" if steps else "template",
        steps=json.dumps([{"speak": s.speak, "show": s.show} for s in (steps or template_steps(kind))],
                         ensure_ascii=False),
        loan_limit=loan_limit(session, member.group_id, member.id, day),
        schemes=json.dumps(_protecting_schemes(member, day)), created_by=created_by)
    session.add(row)
    session.flush()
    audit(session, "livelihood_plan_drafted", created_by, row.id, {"kind": kind, "source": row.source})
    return row


def steps_of(row: LivelihoodPlan) -> list[Line]:
    return [Line(s["speak"], s["show"]) for s in json.loads(row.steps)]


def schemes_of(row: LivelihoodPlan) -> list[str]:
    return list(json.loads(row.schemes))


def _work(session: Session, row: LivelihoodPlan) -> Line:
    activity = session.get(Activity, row.activity_id) if row.activity_id else None
    if activity is not None and activity.name:
        return Line(activity.name, activity.name)
    return say(f"activity_name_{row.kind}")


def read_back(session: Session, row: LivelihoodPlan) -> Line:
    """The plan in her words: the steps, then the money she said and what her bylaws allow."""
    parts = [say("livelihood_plan_intro", work=_work(session, row), count=count_line(len(steps_of(row))))]
    parts += steps_of(row)
    if row.amount_needed:
        parts.append(say("livelihood_plan_amount", amount=row.amount_needed))
        if row.loan_limit:                          # none, or ₹0 today: nothing to promise
            parts.append(say("livelihood_plan_loan", limit=row.loan_limit))
    if schemes_of(row):
        parts.append(say("livelihood_plan_insurance"))
    parts.append(say("livelihood_plan_question"))
    return Line(" ".join(p.speak for p in parts), " ".join(p.show for p in parts))


def get_plan(session: Session, plan_id: str) -> LivelihoodPlan:
    row = session.get(LivelihoodPlan, plan_id)
    if row is None:
        raise api_error("unknown_plan", "livelihood_plan_unknown", 404)
    return row


def answer_plan(session: Session, row: LivelihoodPlan, decision: str | None, person_id: str) -> str:
    """Her reply to the read-back: kept | dropped | unclear | already."""
    if row.status != DRAFT:
        return "already"
    if decision not in ("yes", "no"):
        return "unclear"
    row.status = KEPT if decision == "yes" else DROPPED
    row.confirmed_at = now() if decision == "yes" else None
    session.add(row)
    audit(session, f"livelihood_plan_{row.status}", person_id, row.id, {})
    return row.status


def plans_of(session: Session, group_id: str, member_id: str) -> list[LivelihoodPlan]:
    """Her kept plans, newest first."""
    return list(session.exec(select(LivelihoodPlan).where(
        LivelihoodPlan.group_id == group_id, LivelihoodPlan.member_id == member_id, LivelihoodPlan.status == KEPT)
        .order_by(LivelihoodPlan.created_at.desc(), LivelihoodPlan.id.desc())).all())   # type: ignore[union-attr]
