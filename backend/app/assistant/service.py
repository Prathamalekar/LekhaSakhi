"""Answer one question: rules first (0 tokens), Gemini only if needed (one tiny call), our code answers."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlmodel import Session

from ..core.phrases import say
from ..models import Event
from ..notes.gemini_client import DraftError
from ..core.settings import Settings
from .agent import GeminiRouter, ToolRouter
from .summarizer import GeminiSummarizer
from .router import command_amount, route
from .tools import KIND_OF_TOOL, Answer, build_ctx, execute, propose_action

RouterFactory = Callable[[Settings], ToolRouter | None]
SummarizerFactory = Callable[[Settings], Any]
_summarizers: dict[tuple, GeminiSummarizer] = {}


def default_summarizer_factory(settings: Settings):
    if not settings.gemini_api_key:
        return None
    key = (settings.gemini_api_key, settings.gemini_model, settings.gemini_fallback_model)
    if key not in _summarizers:
        _summarizers[key] = GeminiSummarizer(settings.gemini_api_key, settings.gemini_model,
                                             min(settings.notes_timeout_seconds, 20), settings.gemini_fallback_model)
    return _summarizers[key]


_routers: dict[tuple, GeminiRouter] = {}


def default_router_factory(settings: Settings) -> ToolRouter | None:
    """One router per key and models, kept alive: it remembers each model's thinking level between questions."""
    if not settings.gemini_api_key:
        return None
    key = (settings.gemini_api_key, settings.gemini_model, settings.gemini_fallback_model, settings.notes_timeout_seconds)
    if key not in _routers:
        _routers[key] = GeminiRouter(settings.gemini_api_key, settings.gemini_model,
                                     min(settings.notes_timeout_seconds, 12), settings.gemini_fallback_model)
    return _routers[key]


@dataclass
class Result:
    question: str
    answer: Answer
    via: str                     # rules | gemini | fallback
    model: str | None = None
    notes: list[str] = field(default_factory=list)


def ask(session: Session, settings: Settings, question: str, alternatives: list[str], meeting_id: str | None,
        context_member_id: str | None, factory: RouterFactory = default_router_factory,
        summarizer_factory: SummarizerFactory = default_summarizer_factory, requested_by: str = "dev-local") -> Result:
    ctx = build_ctx(session, meeting_id, context_member_id)
    if ctx is None:
        return Result(question, Answer(say("assistant_no_group"), "cannot_answer", {}), "rules")
    ctx.summarizer = summarizer_factory(settings)
    ctx.requested_by = requested_by

    texts = [t for t in dict.fromkeys([question, *alternatives]) if t and t.strip()]
    plan = None
    for text in texts:                                   # Chrome's other guesses can rescue a misheard word
        plan = route(text, ctx.index, context_member_id is not None)
        if plan:
            break
    via, model, notes = "rules", None, []
    if plan is None:
        router = factory(settings)
        if router is None:
            plan = ("cannot_answer", {"reason": "no rule matched and no Gemini key"})
        else:
            context = next((m.name_roman for m in ctx.members if m.id == context_member_id), None)
            try:
                plan = router.route(texts[0] if texts else question, [m.name_roman for m in ctx.members], context)
                via, model = "gemini", router.model_id
            except DraftError as exc:
                notes.append(f"gemini_{exc.kind}")
                return _log(session, ctx, Result(question, Answer(say("assistant_busy"), "cannot_answer", {}), "fallback",
                                                 notes=notes))

    tool, args = plan
    if tool in KIND_OF_TOOL:
        amount = next((a for a in (command_amount(t) for t in texts) if a is not None), None)
        member = args.get("member") if isinstance(args.get("member"), str) else None
        answer = propose_action(ctx, tool, member, amount, texts[0] if texts else question)
    else:
        if tool == "meeting_summary" and not args.get("question"):
            args = {**args, "question": texts[0] if texts else question}
        answer = execute(ctx, tool, args)
        if tool == "meeting_summary" and answer.data.get("model"):
            via, model = "gemini", answer.data["model"]
    notes += ctx.notes_used
    return _log(session, ctx, Result(question, answer, via, model, notes))


def _log(session: Session, ctx, result: Result) -> Result:
    detail: dict[str, Any] = {"question": result.question, "tool": result.answer.tool, "args": result.answer.args,
                              "via": result.via, "model": result.model}
    session.add(Event(meeting_id=ctx.meeting.id if ctx and ctx.meeting else None, member_id=result.answer.member_id,
                      kind="assistant_asked", detail=json.dumps(detail, ensure_ascii=False, default=str)))
    session.commit()
    return result
