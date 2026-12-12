"""POST /api/assistant/ask: LekhaSakhi answers a spoken question by voice."""

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

import json

from ..assistant.service import ask, default_router_factory, default_summarizer_factory
from ..approvals.models import DRAFT, Proposal
from ..approvals.proposals import _count, cancel, refresh, submit
from ..assistant.tools import build_ctx
from ..identity import Person, current_person
from ..voice.parse.intents import yes_no
from ..core.phrases import say
from ..models import Event, Member
from ..core.errors import ApiError
from ..schemas import ActionAnswerIn, ActionAnswerOut, AskIn, AskOut
from ..core.settings import Settings
from .common import get_session, get_settings, phrase

router = APIRouter()


@router.post("/assistant/ask", response_model=AskOut)
def ask_route(body: AskIn, request: Request, session: Session = Depends(get_session),
              settings: Settings = Depends(get_settings), person: Person = Depends(current_person)) -> AskOut:
    factory = getattr(request.app.state, "assistant_router_factory", default_router_factory)
    summarizer = getattr(request.app.state, "assistant_summarizer_factory", default_summarizer_factory)
    r = ask(session, settings, body.question, body.alternatives, body.meeting_id, body.context_member_id, factory,
            summarizer, requested_by=person.id)
    return AskOut(question=r.question, answer=phrase(r.answer.line), tool=r.answer.tool, args=r.answer.args,
                  via=r.via, model=r.model, member_id=r.answer.member_id, data=r.answer.data, notes=r.notes,
                  pending_action=r.answer.pending_action)


@router.post("/assistant/actions/{action_id}/answer", response_model=ActionAnswerOut)
def answer_action(action_id: str, body: ActionAnswerIn, session: Session = Depends(get_session)) -> ActionAnswerOut:
    """Her reply to the read-back. "haan" sends the request to the office bearers (nothing moves yet),
    "nahi" cancels it, anything else asks again."""
    proposal = session.get(Proposal, action_id)
    if proposal is None or proposal.kind not in ("loan", "withdrawal", "deposit"):
        raise ApiError(404, "unknown_action", f"No action {action_id}.")
    refresh(session, proposal)
    ctx = build_ctx(session, proposal.meeting_id, proposal.for_member_id)
    if proposal.status != DRAFT:
        line, result = say("action_already_decided"), "refused"
    else:
        decision = body.decision or next((d for d in (yes_no(t) for t in [body.text, *body.alternatives] if t) if d), None)
        if decision == "yes":
            submit(session, proposal, consent="said:haan")        # her own yes to the read-back
            line, result = say("action_submitted", count=_count(proposal.required_count)), "submitted"
        elif decision == "no":
            cancel(session, proposal, body.text or "nahi")
            line, result = say("action_cancelled"), "cancelled"
        else:
            line, result = say("action_say_yes_no"), "unclear"
        if result != "unclear":
            session.add(Event(meeting_id=proposal.meeting_id, member_id=proposal.for_member_id,
                              kind=f"fund_action_{proposal.status}",
                              detail=json.dumps({"proposal": proposal.id, "kind": proposal.kind,
                                                 "said": body.text or body.decision}, ensure_ascii=False)))
    session.commit()
    member = session.get(Member, proposal.for_member_id)
    balance = ctx.balance(member)
    return ActionAnswerOut(result=result, answer=phrase(line), action_id=proposal.id, member_id=member.id,
                           fund_balance=ctx.khata().available, savings_total=balance.savings_total,
                           loan_principal=balance.loan_principal, status=proposal.status,
                           needs=proposal.required_count)
