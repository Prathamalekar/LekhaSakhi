"""planner: her goals and the schemes she may join (her own only), and the group's readiness for a
bank loan and the mission's funds."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..core.audit import audit
from ..core.errors import api_error
from ..core.phrases import Line, count_line, say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..models import Member
from ..planner import goals as g
from ..planner.models import GOAL_KINDS, Enrolment
from ..planner.readiness import fund_readiness, loan_readiness
from ..planner.schemes import all_schemes, match_schemes, premium_calendar, refer, scheme_rules
from ..registry.members import update_member
from ..schemas import PhraseOut
from ..voice.parse.intents import yes_no
from .common import get_session, get_settings, phrase, the_group, today

router = APIRouter()


def _member(session: Session, member_id: str) -> Member:
    member = session.get(Member, member_id)
    if member is None:
        raise api_error("unknown_member", "attendance_unknown_member", 404)
    return member


class GoalOut(BaseModel):
    goal_id: str
    kind: str
    title: str
    amount: int
    target_date: date
    saved: int
    still_needed: int
    status: str                         # on_track | behind | reached
    meetings_left: int
    per_meeting: int
    per_meeting_with_interest: int
    line: PhraseOut


class GoalsOut(BaseModel):
    goals: list[GoalOut]
    kinds: list[str]


class GoalIn(BaseModel):
    kind: str
    amount: int = Field(strict=True, gt=0)
    target_date: date
    title: str = ""
    utterance: str = ""


class GoalDraftOut(BaseModel):
    goal_id: str
    status: str
    line: PhraseOut                     # the read-back, then "haan?"


class GoalAnswerIn(BaseModel):
    text: str = ""
    alternatives: list[str] = []
    decision: Literal["yes", "no"] | None = None


class GoalAnswerOut(BaseModel):
    goal_id: str
    result: str                         # kept | dropped | unclear | already
    status: str
    line: PhraseOut


class GoalCloseIn(BaseModel):
    reached: bool


@router.get("/members/{member_id}/goals", response_model=GoalsOut)
def my_goals(member_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    """`goal_progress` for each of her active goals, with `goal_plan`'s amount per meeting."""
    member = _member(session, member_id)
    progress = g.goal_progress(session, member.group_id, member.id, today(settings))
    return GoalsOut(goals=[GoalOut(**{k: v for k, v in p.facts().items() if k != "target_date"},
                                   target_date=p.goal.target_date, line=phrase(g.progress_line(p)))
                           for p in progress], kinds=list(GOAL_KINDS))


@router.post("/members/{member_id}/goals", response_model=GoalDraftOut)
def new_goal(member_id: str, body: GoalIn, session: Session = Depends(get_session),
             settings: Settings = Depends(get_settings), person: Person = Depends(current_person)):
    """`create_goal`: a draft, read back; kept only after her "haan"."""
    member = _member(session, member_id)
    day = today(settings)
    goal = g.draft_goal(session, group_id=member.group_id, member_id=member.id, kind=body.kind, amount=body.amount,
                        target_date=body.target_date, title=body.title, utterance=body.utterance,
                        created_by=person.id, day=day)
    out = GoalDraftOut(goal_id=goal.id, status=goal.status, line=phrase(g.read_back(session, goal, day)))
    session.commit()
    return out


@router.post("/planner/goals/{goal_id}/answer", response_model=GoalAnswerOut)
def answer_goal(goal_id: str, body: GoalAnswerIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)):
    """Her "haan" keeps the goal; "nahi" drops it; anything else asks again."""
    goal = g.get_goal(session, goal_id)
    decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
    result = g.answer_goal(session, goal, decision, person.id)
    line = {"kept": say("goal_kept"), "dropped": say("goal_dropped"), "unclear": say("goal_say_yes_no")} \
        .get(result, say("goal_not_active"))
    out = GoalAnswerOut(goal_id=goal.id, result=result, status=goal.status, line=phrase(line))
    session.commit()
    return out


@router.post("/planner/goals/{goal_id}/close", response_model=GoalAnswerOut)
def close_goal(goal_id: str, body: GoalCloseIn, session: Session = Depends(get_session),
               person: Person = Depends(current_person)):
    goal = g.close_goal(session, g.get_goal(session, goal_id), reached=body.reached, person_id=person.id)
    out = GoalAnswerOut(goal_id=goal.id, result=goal.status, status=goal.status, line=phrase(say("goal_closed")))
    session.commit()
    return out


# ---- schemes ----------------------------------------------------------------------------------

class RateOut(BaseModel):
    tenths: int                         # tenths of a percent per year: 71 is 7.1%
    from_date: str                      # the quarter it was notified for
    to_date: str
    source: str


class SchemeOut(BaseModel):
    id: str
    name: str
    name_hi: str
    kind: str
    age_from: int | None
    age_to: int | None
    daughter_under: int | None
    needs: list[str]
    amount: int | None
    every: str
    how: str
    at_most_per_year: int | None
    cover_from: str | None
    pay_by: str | None
    benefit: str
    documents: list[str]
    where_to_apply: list[str]
    source: str
    checked: bool                       # a person has read it against its source
    rate: RateOut | None = None         # this quarter's checked rate (refresh_rates); None: ask the bank


class MatchOut(SchemeOut):
    status: str                         # may | unknown | joined
    reasons: list[str]
    contribution_at_her_age: dict[str, int]


class DueOut(BaseModel):
    scheme: str
    on: date | None                     # None: every month
    amount: int | None
    every: str


class MySchemesOut(BaseModel):
    schemes: list[MatchOut]
    enrolled: dict[str, str]            # scheme -> status
    calendar: list[DueOut]
    line: PhraseOut


class SchemeEnrolmentIn(BaseModel):
    status: Literal["interested", "applied", "active", "stopped"]
    enrolled_on: date | None = None
    valid_until: date | None = None
    amount: int | None = Field(default=None, strict=True, ge=0)


class SchemeEnrolmentOut(BaseModel):
    scheme: str
    status: str
    line: PhraseOut


@router.get("/schemes", response_model=list[SchemeOut])
def schemes() -> list[dict[str, Any]]:
    """Every scheme's facts, from the checked files in planner/schemes/."""
    return [s.facts() for s in all_schemes().values()]


class ReferralOut(BaseModel):
    scheme_id: str
    line: PhraseOut                     # where to go, what to take, what to say there
    source: str                         # the scheme's official page (scheme_links)
    checked: bool                       # a person matched the facts to that page


@router.get("/schemes/{scheme_id}/referral", response_model=ReferralOut)
def scheme_referral(scheme_id: str) -> ReferralOut:
    """`refer`: the desk to go to, the papers to take and what to say there, in her language, with the
    scheme's official page. The bank or office decides; the app only points the way."""
    scheme = scheme_rules(scheme_id)
    return ReferralOut(scheme_id=scheme.id, line=phrase(refer(scheme)), source=scheme.source, checked=scheme.checked)


def _enrolments(session: Session, member_id: str) -> list[Enrolment]:
    return list(session.exec(select(Enrolment).where(Enrolment.member_id == member_id)
                             .order_by(Enrolment.created_at)).all())


@router.get("/members/{member_id}/schemes", response_model=MySchemesOut)
def my_schemes(member_id: str, daughter_under_10: bool | None = None, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings)):
    """`match_schemes` and `premium_calendar`: what she may join, and when money must be ready."""
    member = _member(session, member_id)
    day = today(settings)
    mine = {e.scheme: e for e in _enrolments(session, member.id)}
    joined = {k for k, e in mine.items() if e.status in ("applied", "active")}
    matches = match_schemes(member, day, joined=joined, daughter_under_10=daughter_under_10)
    calendar = premium_calendar([(k, e.amount) for k, e in mine.items() if e.status == "active"], day)
    return MySchemesOut(schemes=[m.facts() for m in matches], enrolled={k: e.status for k, e in mine.items()},
                        calendar=[DueOut(scheme=d.scheme, on=d.on, amount=d.amount, every=d.every) for d in calendar],
                        line=phrase(say("sakhi_schemes", count=count_line(sum(1 for m in matches if m.status != "joined")))))


@router.post("/members/{member_id}/schemes/{scheme_id}", response_model=SchemeEnrolmentOut)
def record_enrolment(member_id: str, scheme_id: str, body: SchemeEnrolmentIn, session: Session = Depends(get_session),
                     settings: Settings = Depends(get_settings), person: Person = Depends(current_person)):
    """`record_enrolment`: she is joining or joined; an active insurance fills LokOS's insurance type
    and validity date on her profile."""
    member = _member(session, member_id)
    scheme = scheme_rules(scheme_id)
    row = next((e for e in _enrolments(session, member.id) if e.scheme == scheme.id), None)
    if row is None:
        row = Enrolment(group_id=member.group_id, member_id=member.id, scheme=scheme.id, created_by=person.id)
    row.status, row.enrolled_on, row.valid_until = body.status, body.enrolled_on, body.valid_until
    row.amount = body.amount if body.amount is not None else row.amount
    session.add(row)
    if body.status == "active" and scheme.lokos_insurance:
        update_member(session, member, {"insurance_type": scheme.lokos_insurance,
                                        "insurance_valid_until": body.valid_until}, settings=settings,
                      changed_by=person.id)
    audit(session, "scheme_enrolment", person.id, row.id, {"scheme": scheme.id, "status": body.status})
    out = SchemeEnrolmentOut(scheme=scheme.id, status=row.status,
                       line=phrase(say("scheme_saved", scheme=Line(scheme.name_hi, scheme.name))))
    session.commit()
    return out


# ---- the group's readiness --------------------------------------------------------------------

class ReadinessOut(BaseModel):
    loan: dict[str, Any]
    funds: dict[str, Any]
    line: PhraseOut


@router.get("/planner/readiness", response_model=ReadinessOut)
def readiness(want: int | None = None, session: Session = Depends(get_session),
              settings: Settings = Depends(get_settings)):
    """`loan_readiness` and `fund_readiness`: estimates from the books; the bank or the mission decides."""
    group, day = the_group(session), today(settings)
    loan = loan_readiness(session, group, day, want if want and want > 0 else None)
    return ReadinessOut(loan=loan.facts(), funds=fund_readiness(session, group, day).facts(),
                        line=phrase(say("sakhi_bank_loan", amount=loan.likely)))
