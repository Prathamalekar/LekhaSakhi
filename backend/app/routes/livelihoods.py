"""livelihoods: her activities, her income and cost diary, her Lakhpati Didi progress, her plans to
grow her income and her record for the Digital Aajeevika Register. Her own record: only she can call
these (routes/access.py's OWN rule)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..core.errors import api_error
from ..core.phrases import say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..livelihoods import aajeevika, diary, plan
from ..livelihoods.models import ACTIVITY_KINDS
from ..models import Member
from ..schemas import PhraseOut
from ..voice import services
from ..voice.parse.intents import yes_no
from .common import get_session, get_settings, phrase, today

router = APIRouter()


def _member(session: Session, member_id: str) -> Member:
    member = session.get(Member, member_id)
    if member is None:
        raise api_error("unknown_member", "attendance_unknown_member", 404)
    return member


class ActivityOut(BaseModel):
    id: str
    kind: str
    name: str
    started_on: date | None


class DiaryEntryOut(BaseModel):
    id: str
    activity_id: str | None
    direction: str
    amount: int
    day: date
    note: str


class LakhpatiOut(BaseModel):
    yearly_estimate: int
    mark: int
    gap: int
    months_recorded: int
    seasons_recorded: int
    seasons_needed: int
    reached: bool


class IncomeOut(BaseModel):
    activities: list[ActivityOut]
    kinds: list[str]
    income: int
    costs: int
    net: int
    recent: list[DiaryEntryOut]
    lakhpati: LakhpatiOut
    line: PhraseOut


class ActivityIn(BaseModel):
    kind: str
    name: str = ""
    started_on: date | None = None


class DiaryEntryIn(BaseModel):
    direction: Literal["in", "out"]
    amount: int = Field(strict=True, gt=0)
    day: date | None = None
    activity_id: str | None = None
    note: str = ""
    utterance: str = ""


class EntryDraftOut(BaseModel):
    entry_id: str
    status: str
    line: PhraseOut


class EntryAnswerIn(BaseModel):
    text: str = ""
    alternatives: list[str] = []
    decision: Literal["yes", "no"] | None = None


class EntryAnswerOut(BaseModel):
    entry_id: str
    result: str                         # kept | dropped | unclear | already
    status: str
    line: PhraseOut


@router.get("/members/{member_id}/income", response_model=IncomeOut)
def my_income(member_id: str, session: Session = Depends(get_session), settings: Settings = Depends(get_settings)):
    """`income_summary` over the last year, her recent entries and `lakhpati_progress`."""
    member = _member(session, member_id)
    day = today(settings)
    start = day - timedelta(days=365)
    summary = diary.income_summary(session, member.group_id, member.id, start, day)
    lakh = diary.lakhpati_progress(session, member.group_id, member.id, day)
    recent = diary.entries_of(session, member.group_id, member.id, start, day)[-20:]
    return IncomeOut(
        activities=[ActivityOut(id=a.id, kind=a.kind, name=a.name, started_on=a.started_on)
                    for a in diary.activities_of(session, member.group_id, member.id)],
        kinds=list(ACTIVITY_KINDS), income=summary.income, costs=summary.costs, net=summary.net,
        recent=[DiaryEntryOut(id=r.id, activity_id=r.activity_id, direction=r.direction, amount=r.amount, day=r.day,
                         note=r.note) for r in reversed(recent)],
        lakhpati=LakhpatiOut(**{k: v for k, v in lakh.facts().items() if k != "estimate"}),
        line=phrase(say("sakhi_income", income=summary.income, costs=summary.costs)))


@router.post("/members/{member_id}/activities", response_model=ActivityOut)
def add_activity(member_id: str, body: ActivityIn, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)):
    member = _member(session, member_id)
    row = diary.add_activity(session, group_id=member.group_id, member_id=member.id, kind=body.kind, name=body.name,
                             started_on=body.started_on, created_by=person.id)
    out = ActivityOut(id=row.id, kind=row.kind, name=row.name, started_on=row.started_on)
    session.commit()
    return out


@router.post("/members/{member_id}/income", response_model=EntryDraftOut)
def log_income(member_id: str, body: DiaryEntryIn, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings), person: Person = Depends(current_person)):
    """`log_income`: a draft, read back; it counts after her "haan"."""
    member = _member(session, member_id)
    day = today(settings)
    row = diary.log_income(session, group_id=member.group_id, member_id=member.id, direction=body.direction,
                           amount=body.amount, day_of=body.day or day, activity_id=body.activity_id, note=body.note,
                           utterance=body.utterance, created_by=person.id, day=day)
    out = EntryDraftOut(entry_id=row.id, status=row.status, line=phrase(diary.read_back(row)))
    session.commit()
    return out


@router.post("/livelihoods/entries/{entry_id}/answer", response_model=EntryAnswerOut)
def answer_entry(entry_id: str, body: EntryAnswerIn, session: Session = Depends(get_session),
                 person: Person = Depends(current_person)):
    row = diary.get_entry(session, entry_id)
    decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
    result = diary.answer_entry(session, row, decision, person.id)
    line = {"kept": say("income_kept"), "dropped": say("income_dropped"), "unclear": say("goal_say_yes_no")} \
        .get(result, say("income_unknown"))
    out = EntryAnswerOut(entry_id=row.id, result=result, status=row.status, line=phrase(line))
    session.commit()
    return out



# ---- Her plan to grow her income ---------------------------------------------------------------

def get_drafter(settings: Settings = Depends(get_settings)):
    """The model drafts the plan's steps whenever its key is set; without it, the checked template."""
    return services.router_for(settings)


class PlanIn(BaseModel):
    activity_id: str | None = None      # one of her activities, or
    kind: str | None = None             # a kind of work she has not added yet
    wish: str = ""                      # her words: what she wants to grow
    amount_needed: int | None = Field(default=None, strict=True, ge=0)   # what she said it needs


class PlanDraftOut(BaseModel):
    plan_id: str
    status: str
    source: str                         # model | template
    line: PhraseOut


class PlanOut(BaseModel):
    plan_id: str
    activity_id: str | None
    kind: str
    wish: str
    amount_needed: int
    loan_limit: int | None
    steps: list[PhraseOut]
    schemes: list[str]
    source: str
    status: str
    line: PhraseOut


class PlanAnswerOut(BaseModel):
    plan_id: str
    result: str                         # kept | dropped | unclear | already
    status: str
    line: PhraseOut


def _plan_out(session: Session, row) -> PlanOut:
    return PlanOut(plan_id=row.id, activity_id=row.activity_id, kind=row.kind, wish=row.wish,
                   amount_needed=row.amount_needed, loan_limit=row.loan_limit,
                   steps=[phrase(s) for s in plan.steps_of(row)], schemes=plan.schemes_of(row), source=row.source,
                   status=row.status, line=phrase(plan.read_back(session, row)))


@router.post("/members/{member_id}/livelihood-plans", response_model=PlanDraftOut)
def draft_plan(member_id: str, body: PlanIn, session: Session = Depends(get_session),
               settings: Settings = Depends(get_settings), drafter=Depends(get_drafter),
               person: Person = Depends(current_person)):
    """`livelihood_plan`: a draft, read back; it is kept after her "haan", and nothing is applied for."""
    member = _member(session, member_id)
    row = plan.livelihood_plan(session, member, activity_id=body.activity_id, kind=body.kind, wish=body.wish,
                               amount_needed=body.amount_needed, drafter=drafter, day=today(settings),
                               created_by=person.id)
    out = PlanDraftOut(plan_id=row.id, status=row.status, source=row.source, line=phrase(plan.read_back(session, row)))
    session.commit()
    return out


@router.get("/members/{member_id}/livelihood-plans", response_model=list[PlanOut])
def my_plans(member_id: str, session: Session = Depends(get_session)):
    """Her kept plans, newest first."""
    member = _member(session, member_id)
    return [_plan_out(session, row) for row in plan.plans_of(session, member.group_id, member.id)]


@router.post("/livelihoods/plans/{plan_id}/answer", response_model=PlanAnswerOut)
def answer_plan(plan_id: str, body: EntryAnswerIn, session: Session = Depends(get_session),
                person: Person = Depends(current_person)):
    row = plan.get_plan(session, plan_id)
    decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
    result = plan.answer_plan(session, row, decision, person.id)
    line = {"kept": say("livelihood_plan_kept"), "dropped": say("livelihood_plan_dropped"),
            "unclear": say("goal_say_yes_no")}.get(result, say("livelihood_plan_unknown"))
    out = PlanAnswerOut(plan_id=row.id, result=result, status=row.status, line=phrase(line))
    session.commit()
    return out


# ---- Her record for the Digital Aajeevika Register ----------------------------------------------

@router.get("/members/{member_id}/aajeevika.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}, "description": "Her diary by month and activity"}})
def aajeevika_export(member_id: str, start: date | None = None, end: date | None = None,
                     session: Session = Depends(get_session), settings: Settings = Depends(get_settings),
                     person: Person = Depends(current_person)) -> Response:
    """`aajeevika_export`: her kept diary by month and activity, only with her consent to share with
    LokOS (which keeps the Register). The default period is the last year."""
    from ..core.audit import audit

    member = _member(session, member_id)
    end = end or today(settings)
    start = start or end - timedelta(days=365)
    if start > end:
        raise api_error("bad_period", "report_bad_period", 422)
    rows = aajeevika.aajeevika_rows(session, member, start, end)
    audit(session, "aajeevika_exported", person.id, member.id, {"rows": len(rows)})
    session.commit()
    return Response(content=aajeevika.aajeevika_csv(member, rows), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="aajeevika-{start}-{end}.csv"'})
