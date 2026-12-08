"""Tier 2 of the assistant: Gemini as a single-shot tool router.

Standard cascaded voice-agent design, tuned for tokens:
  browser speech-to-text -> rules (0 tokens) -> Gemini picks ONE tool (forced function call,
  minimal thinking, tiny prompt: the question + member names) -> our code runs the tool and
  writes the answer -> browser text-to-speech.
There is no second model call to phrase the answer and no history is resent, so a question costs
a few hundred input tokens and a handful of output tokens. The model never sees a balance.
"""

from __future__ import annotations

from typing import Any, Protocol

from ..notes.gemini_client import DraftError, classify, cool, mark_ready, usable
from .tools import DECLARATIONS

SYSTEM_INSTRUCTION = (
    "You route spoken questions in LekhaSakhi, the bookkeeping app of one women's self-help group in India. "
    "Questions come from speech recognition in Hindi, Hinglish or English and may contain errors. "
    "Call exactly one tool. Never answer in text and never state amounts. "
    "Use member names exactly as in the member list. If the question is about the member just discussed "
    "(her, she, uska), use the context member. If no tool fits, call cannot_answer."
)


class ToolRouter(Protocol):
    model_id: str

    def route(self, question: str, members: list[str], context_member: str | None) -> tuple[str, dict[str, Any]]:
        ...


class GeminiRouter:
    def __init__(self, api_key: str, model_id: str, timeout_seconds: int, fallback_model: str | None = None) -> None:
        from google import genai
        from google.genai import types

        self.model_id = model_id
        self._models = [model_id] + ([fallback_model] if fallback_model and fallback_model not in ("none", model_id) else [])
        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))
        # The cheapest thinking level each model accepts, learned once: MINIMAL, then LOW, then none.
        self._thinking: dict[str, str | None] = {}

    def _config(self, model: str):
        t = self._types
        tools = [t.Tool(function_declarations=[
            t.FunctionDeclaration(name=d["name"], description=d["description"], parameters_json_schema=d["parameters"])
            for d in DECLARATIONS])]
        kwargs: dict[str, Any] = dict(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=tools,
            tool_config=t.ToolConfig(function_calling_config=t.FunctionCallingConfig(mode="ANY")),   # must call a tool
            automatic_function_calling=t.AutomaticFunctionCallingConfig(disable=True),            # we run the tool
        )
        level = self._thinking.get(model, "MINIMAL")                                            # routing needs little thought
        if level:
            kwargs["thinking_config"] = t.ThinkingConfig(thinking_level=level)
        return t.GenerateContentConfig(**kwargs)

    def route(self, question: str, members: list[str], context_member: str | None) -> tuple[str, dict[str, Any]]:
        contents = f"Members: {', '.join(members) or 'none'}\nContext member: {context_member or 'none'}\nQuestion: {question}"
        last: DraftError | None = None
        for model in usable(self._models):
            for _attempt in range(3):
                try:
                    response = self._client.models.generate_content(model=model, contents=contents, config=self._config(model))
                except Exception as exc:  # noqa: BLE001 - classified below
                    err = classify(exc, model)
                    level = self._thinking.get(model, "MINIMAL")
                    if err.kind == "invalid" and level and "think" in str(err).lower():
                        self._thinking[model] = "LOW" if level == "MINIMAL" else None   # learn it once, retry
                        continue
                    cool(model, err)
                    last = err
                    break
                mark_ready()
                calls = getattr(response, "function_calls", None) or []
                self.model_id = model
                if not calls:
                    return "cannot_answer", {"reason": "no tool chosen"}
                return calls[0].name, dict(calls[0].args or {})
            # Overloaded, rate-limited, missing or too slow: try the fallback model. Anything else is final.
            if last and last.kind not in ("server", "rate_limit", "unavailable", "timeout"):
                raise last
        if last is None:                  # unreachable: at least one model is always tried
            raise RuntimeError("no model was tried")
        raise last
