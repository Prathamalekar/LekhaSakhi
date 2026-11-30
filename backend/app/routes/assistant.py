"""POST /api/assistant/ask: LekhaSakhi answers a spoken question by voice."""

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from ..assistant.service import ask, default_router_factory
from ..schemas import AskIn, AskOut
from ..settings import Settings
from .common import get_session, get_settings, phrase

router = APIRouter()


@router.post("/assistant/ask", response_model=AskOut)
def ask_route(body: AskIn, request: Request, session: Session = Depends(get_session),
              settings: Settings = Depends(get_settings)) -> AskOut:
    factory = getattr(request.app.state, "assistant_router_factory", default_router_factory)
    r = ask(session, settings, body.question, body.alternatives, body.meeting_id, body.context_member_id, factory)
    return AskOut(question=r.question, answer=phrase(r.answer.line), tool=r.answer.tool, args=r.answer.args,
                  via=r.via, model=r.model, member_id=r.answer.member_id, data=r.answer.data, notes=r.notes)
