"""Gemini for `llm_extract`: structured JSON out, nothing else. Shares the notes client's error
handling and its overload cool-down (app.notes.gemini_client)."""

from __future__ import annotations

from typing import Any

from ...notes.gemini_client import DraftError, classify, cool, mark_ready, usable
from .base import ProviderError

NAME = "gemini"


class GeminiExtractor:
    name = NAME

    def __init__(self, api_key: str, model_id: str, timeout_seconds: int, fallback_model: str | None = None) -> None:
        from google import genai
        from google.genai import types

        self._types = types
        self._models = [model_id] + ([fallback_model] if fallback_model and fallback_model not in ("none", model_id) else [])
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_seconds * 1000))

    def extract(self, system_instruction: str, contents: str, schema: dict[str, Any]) -> str:
        last: DraftError | None = None
        for model in usable(self._models):
            config = self._types.GenerateContentConfig(system_instruction=system_instruction,
                                                       response_mime_type="application/json",
                                                       response_json_schema=schema)
            try:
                response = self._client.models.generate_content(model=model, contents=contents, config=config)
            except Exception as exc:  # API, network and timeout errors
                err = classify(exc, model)
                cool(model, err)
                last = err
                if err.kind in ("server", "rate_limit", "unavailable"):
                    continue
                raise ProviderError(NAME, err.kind, str(err)) from exc
            mark_ready()
            text = getattr(response, "text", None)
            if not text:
                raise ProviderError(NAME, "invalid", "gemini: no text in the answer")
            return text
        raise ProviderError(NAME, last.kind if last else "unavailable", str(last) if last else "gemini: no model")
