"""POST /sakhi/ask: her one Sakhi button, on every screen. Gemini runs the app's own tools for her
(assistant/sakhi.py); with no key or no answer the phone uses its own model instead."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session

from ..assistant.sakhi import ask_sakhi, default_agent
from ..assistant.sakhi_tools import PLACES
from ..core.errors import ApiError
from ..core.settings import Settings
from ..identity import Person, current_person
from ..models import Group
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, the_group, today

router = APIRouter()


class SakhiIn(BaseModel):
    question: str = Field(max_length=1000)
    places: list[str] = []              # the screens this phone can open for her
    member_id: str | None = None        # her own member, when she has more than one
    group_id: str | None = None         # the group she is looking at; else her group
    meeting_id: str | None = None       # the meeting on the group's screen, for the meeting helper


class OpenOut(BaseModel):
    place: str
    amount: int | None = None


class PendingOut(BaseModel):
    kind: str                           # goal | income | loan_request | fund_action
    id: str
    line: PhraseOut                     # the read-back; her "haan" goes to that kind's answer route


class SakhiOut(BaseModel):
    answer: PhraseOut
    via: str                            # gemini | fallback | not_set | busy
    model: str | None = None
    open: OpenOut | None = None
    pending: PendingOut | None = None
    tools: list[str] = []


def _home(session: Session, person: Person) -> Group:
    """Her SHG; or, for a VO's or CLF's people with no SHG, the first federation she serves."""
    from sqlmodel import select

    try:
        return the_group(session)
    except ApiError:
        found = session.exec(select(Group).where(Group.kind.in_(("vo", "clf")))  # type: ignore[attr-defined]
                             .order_by(Group.name, Group.id)).first()
        if found is None:
            raise
        return found


@router.post("/sakhi/ask", response_model=SakhiOut)
def ask(body: SakhiIn, request: Request, session: Session = Depends(get_session),
        settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> SakhiOut:
    """Each tool checks her role itself; row-level security keeps every read inside her groups."""
    group = session.get(Group, body.group_id) if body.group_id else None
    group = group or _home(session, person)
    factory = getattr(request.app.state, "sakhi_agent_factory", default_agent)
    r = ask_sakhi(session, settings, person, group, body.question, places=[p for p in body.places if p in PLACES],
                  day=today(settings), agent=factory(settings), member_id=body.member_id,
                  meeting_id=body.meeting_id)
    pending: dict[str, Any] | None = r.pending
    out = SakhiOut(answer=phrase(r.line), via=r.via, model=r.model,
                   open=OpenOut(**r.opened) if r.opened else None,
                   pending=PendingOut(kind=pending["kind"], id=pending["id"],
                                      line=PhraseOut(speak=pending["speak"], show=pending["show"])) if pending else None,
                   tools=r.tools)
    session.commit()
    return out
