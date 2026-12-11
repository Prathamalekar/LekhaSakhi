"""notify over HTTP: her balance by phone call, and the group's message log (ids and statuses only)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlmodel import Session, select

from ..core.errors import fail
from ..core.phrases import say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..notify.models import SENT, Message
from ..notify.service import balance_call as call_her
from ..schemas import PhraseOut
from .common import get_session, get_settings, phrase, the_group, the_member

router = APIRouter()


class BalanceCallOut(BaseModel):
    status: str
    line: PhraseOut


class MessageOut(BaseModel):
    id: str
    member_id: str
    kind: str
    channel: str
    status: str
    attempts: int
    error: str
    created_at: datetime
    sent_at: datetime | None


@router.post("/members/{member_id}/balance-call", response_model=BalanceCallOut)
def balance_call(member_id: str, request: Request, session: Session = Depends(get_session),
                 settings: Settings = Depends(get_settings),
                 person: Person = Depends(current_person)) -> BalanceCallOut:
    """Her phone rings and a Hindi voice reads out her savings and loan: spoken only to her."""
    message = call_her(session, settings, the_member(session, member_id), by=person.id,
                       transport=request.app.state.notify_transport)
    session.commit()
    if message.status != SENT:
        fail("call_failed", "notify_call_failed", 502)
    return BalanceCallOut(status=message.status, line=phrase(say("notify_call_placed")))


@router.get("/messages", response_model=list[MessageOut])
def messages(limit: int = 50, session: Session = Depends(get_session)) -> list[MessageOut]:
    """The group's latest messages: what was sent, failed or waits. Never their words."""
    group = the_group(session)
    rows = session.exec(select(Message).where(Message.group_id == group.id)
                        .order_by(Message.created_at.desc()).limit(min(max(limit, 1), 200))).all()  # type: ignore[attr-defined]
    return [MessageOut(**r.model_dump(include=set(MessageOut.model_fields))) for r in rows]
