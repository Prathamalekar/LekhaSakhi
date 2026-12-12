"""notify over HTTP: her balance by phone call, her choices for messages (by voice, kept after her
"haan"), and the group's message log (ids and statuses only)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..core.errors import api_error, fail
from ..core.phrases import say
from ..core.settings import Settings
from ..identity import Person, current_person
from ..notify import preferences as prefs
from ..notify.models import SENT, Message, Preference
from ..notify.service import balance_call as call_her
from ..schemas import PhraseOut
from ..voice.parse.intents import yes_no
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


# ---- Her choices: channel, language, the hour ---------------------------------------------------

class PreferencesIn(BaseModel):
    words: str = Field("", max_length=500)          # what she said; heard by fixed keyword rules
    channel: Literal["whatsapp", "voice_note", "none"] | None = None
    language: str | None = Field(None, max_length=8)
    remind_hour: int | None = Field(None, ge=0, le=23)


class PreferencesOut(BaseModel):
    id: str | None                  # None: the defaults, before she chose
    channel: str
    language: str
    remind_hour: int
    status: str
    line: PhraseOut                 # her choices in one line
    lines: list[PhraseOut] = []     # a draft: read back, then "सही है?"


class PreferencesAnswerIn(BaseModel):
    text: str = ""
    alternatives: list[str] = []
    decision: Literal["yes", "no"] | None = None


class PreferencesAnswerOut(BaseModel):
    result: str                     # kept | dropped | unclear | already
    line: PhraseOut


def _preferences_out(row: Preference, lines: list | None = None) -> PreferencesOut:
    return PreferencesOut(id=row.id if row.created_by != "default" else None, channel=row.channel,
                          language=row.language, remind_hour=row.remind_hour, status=row.status,
                          line=phrase(prefs.describe(row)), lines=[phrase(x) for x in lines or []])


@router.get("/members/{member_id}/message-preferences", response_model=PreferencesOut)
def preferences(member_id: str, session: Session = Depends(get_session)) -> PreferencesOut:
    """Her choices as they count now (the defaults until she chose)."""
    return _preferences_out(prefs.preferences_of(session, the_member(session, member_id)))


@router.post("/members/{member_id}/message-preferences", response_model=PreferencesOut)
def set_preferences(member_id: str, body: PreferencesIn, session: Session = Depends(get_session),
                    person: Person = Depends(current_person)) -> PreferencesOut:
    """`set_preferences`: her words (or the screen's choices) become a draft, read back to her."""
    row = prefs.set_preferences(session, the_member(session, member_id), words=body.words, channel=body.channel,
                                language=body.language, remind_hour=body.remind_hour, by=person.id)
    session.commit()
    return _preferences_out(row, prefs.read_back(row))


@router.post("/notify/preferences/{preference_id}/answer", response_model=PreferencesAnswerOut)
def answer_preferences(preference_id: str, body: PreferencesAnswerIn, session: Session = Depends(get_session),
                       person: Person = Depends(current_person)) -> PreferencesAnswerOut:
    """Her "haan" keeps the new choices; "na" keeps the old ones."""
    row = session.get(Preference, preference_id)
    if row is None:
        raise api_error("not_found", "notify_pref_unknown", 404)
    decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
    result = prefs.answer_preferences(session, row, decision, person.id)
    session.commit()
    line = {"kept": say("notify_pref_kept"), "dropped": say("notify_pref_dropped"),
            "unclear": say("goal_say_yes_no")}.get(result, say("notify_pref_unknown"))
    return PreferencesAnswerOut(result=result, line=phrase(line))
