"""Meeting summaries and open questions about a meeting, answered by Gemini from the notes JSON.

Gemini gets the complete notes JSON minus the ledger part (money, attendance, corrections): our code
says those itself, exactly, before Gemini's answer. That keeps "AI never touches money" true and saves
tokens. One structured call per (notes version, question); answers are cached, so asking again is free.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

from ..notes.gemini_client import DraftError, classify, cool, mark_ready, usable

LEDGER_KEYS = ("money_summary", "corrections", "attendance", "section_status", "meta")

SYSTEM_INSTRUCTION = (
    "You answer questions about one meeting of a women's self-help group in rural India, using only the "
    "meeting notes JSON you are given. Answer in simple spoken Hindi (Devanagari), at most 60 words, for women "
    "who may not read; also give the same answer in Roman Hinglish. Never state amounts of savings, repayments, "
    "interest, fines, balances or cash: the app says those itself. Amounts in loan requests may be mentioned. "
    "Use member names as written in the notes. If the notes don't answer the question, say so briefly."
)

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer_hi": {"type": "string", "description": "The answer in simple spoken Hindi, Devanagari"},
        "answer_roman": {"type": "string", "description": "The same answer in Roman Hinglish"},
    },
    "required": ["answer_hi", "answer_roman"],
}


class Summarizer(Protocol):
    model_id: str

    def answer(self, notes: dict[str, Any], question: str) -> tuple[str, str]:
        """(Devanagari to speak, Roman to show), or raise DraftError."""
        ...


def notes_for_model(notes: dict[str, Any]) -> dict[str, Any]:
    """The notes JSON without the ledger part. Our code adds attendance and money exactly."""
    return {k: v for k, v in notes.items() if k not in LEDGER_KEYS}


_cache: dict[tuple, tuple[str, str, str]] = {}


def cached_answer(summarizer: Summarizer, key: tuple, notes: dict[str, Any], question: str) -> tuple[str, str, str]:
    """(hindi, roman, model). Same notes version + same question: no second call."""
    if key not in _cache:
        hi, roman = summarizer.answer(notes_for_model(notes), question)
        _cache[key] = (hi, roman, summarizer.model_id)
    return _cache[key]


class GeminiSummarizer:
    def __init__(self, api_key: str, model_id: str, timeout_seconds: int, fallback_model: str | None = None) -> None:
        from google import genai
        from google.genai import types

        self.model_id = model_id
        self._models = [model_id] + ([fallback_model] if fallback_model and fallback_model not in ("none", model_id) else [])
        self._types = types
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))
        self._thinking: dict[str, str | None] = {}     # cheapest level each model accepts, learned once

    def _config(self, model: str):
        t = self._types
        kwargs: dict[str, Any] = dict(system_instruction=SYSTEM_INSTRUCTION, response_mime_type="application/json",
                                      response_json_schema=ANSWER_SCHEMA)
        level = self._thinking.get(model, "MINIMAL")
        if level:
            kwargs["thinking_config"] = t.ThinkingConfig(thinking_level=level)
        return t.GenerateContentConfig(**kwargs)

    def answer(self, notes: dict[str, Any], question: str) -> tuple[str, str]:
        contents = f"Meeting notes JSON:\n{json.dumps(notes, ensure_ascii=False, separators=(',', ':'))}\n\nQuestion: {question}"
        last: DraftError | None = None
        for model in usable(self._models):
            for _attempt in range(3):
                try:
                    response = self._client.models.generate_content(model=model, contents=contents, config=self._config(model))
                except Exception as exc:  # noqa: BLE001 - classified below
                    err = classify(exc, model)
                    level = self._thinking.get(model, "MINIMAL")
                    if err.kind == "invalid" and level and "think" in str(err).lower():
                        self._thinking[model] = "LOW" if level == "MINIMAL" else None
                        continue
                    cool(model, err)
                    last = err
                    break
                mark_ready()
                try:
                    data = json.loads(getattr(response, "text", "") or "{}")
                except json.JSONDecodeError:
                    last = DraftError("invalid", "summary was not JSON")
                    break
                self.model_id = model
                return str(data.get("answer_hi", "")), str(data.get("answer_roman", ""))
            if last and last.kind not in ("server", "rate_limit", "unavailable", "timeout", "invalid"):
                raise last
        if last is None:                  # unreachable: at least one model is always tried
            raise RuntimeError("no model was tried")
        raise last
