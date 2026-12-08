"""POST /api/assistant/ask: LekhaSakhi answers a spoken question by voice."""

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

import json

from ..assistant.service import ask, default_router_factory, default_summarizer_factory
from ..assistant.tools import apply_action, build_ctx
from ..language.intents import yes_no
from ..core.phrases import say
from ..models import Action, Event, Member
from ..core.errors import ApiError
from ..schemas import ActionAnswerIn, ActionAnswerOut, AskIn, AskOut
from ..core.settings import Settings
from .common import get_session, get_settings, phrase
from ..core.time import now

router = APIRouter()


@router.post("/assistant/ask", response_model=AskOut)
def ask_route(body: AskIn, request: Request, session: Session = Depends(get_session),
              settings: Settings = Depends(get_settings)) -> AskOut:
    factory = getattr(request.app.state, "assistant_router_factory", default_router_factory)
    summarizer = getattr(request.app.state, "assistant_summarizer_factory", default_summarizer_factory)
    r = ask(session, settings, body.question, body.alternatives, body.meeting_id, body.context_member_id, factory, summarizer)
    return AskOut(question=r.question, answer=phrase(r.answer.line), tool=r.answer.tool, args=r.answer.args,
                  via=r.via, model=r.model, member_id=r.answer.member_id, data=r.answer.data, notes=r.notes,
                  pending_action=r.answer.pending_action)


@router.post("/assistant/actions/{action_id}/answer", response_model=ActionAnswerOut)
def answer_action(action_id: str, body: ActionAnswerIn, session: Session = Depends(get_session)) -> ActionAnswerOut:
    """The reply to a read-back: "haan" moves the money, "nahi" cancels, anything else asks again."""
    action = session.get(Action, action_id)
    if action is None:
        raise ApiError(404, "unknown_action", f"No action {action_id}.")
    ctx = build_ctx(session, action.meeting_id, action.member_id)
    if action.status != "pending":
        line, result = say("action_already_decided"), "refused"
    else:
        decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
        if decision == "yes":
            line, moved = apply_action(ctx, action)
            result = "confirmed" if moved else "refused"
            action.status = "confirmed" if moved else "cancelled"
        elif decision == "no":
            line, result = say("action_cancelled"), "cancelled"
            action.status = "cancelled"
        else:
            line, result = say("action_say_yes_no"), "unclear"
        if result != "unclear":
            action.decided_at = now()
            session.add(action)
            session.add(Event(meeting_id=action.meeting_id, member_id=action.member_id, kind=f"fund_action_{action.status}",
                              detail=json.dumps({"action": action.id, "kind": action.kind, "amount": action.amount,
                                                 "khata_after": ctx.khata().available, "said": body.text or body.decision},
                                                ensure_ascii=False)))
    session.commit()
    member = session.get(Member, action.member_id)
    balance = ctx.balance(member)
    return ActionAnswerOut(result=result, answer=phrase(line), action_id=action.id, member_id=member.id,
                           fund_balance=ctx.khata().available, savings_total=balance.savings_total,
                           loan_principal=balance.loan_principal)
