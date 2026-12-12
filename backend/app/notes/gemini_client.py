"""The only file that talks to Gemini. One function: send the request, get JSON text back.

Uses google-genai (pinned in requirements.txt) with structured output: response_mime_type
"application/json" plus response_json_schema from NotesDraft. The key stays on the server.
"""

from __future__ import annotations

from typing import Protocol

from .schema import gemini_schema

# Last thing we learned about the key at runtime, for /api/config and Settings.
_runtime_status: dict[str, str] = {}


class DraftError(Exception):
    """kind: timeout | rate_limit | server | rejected | blocked | invalid | unavailable"""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind

    @property
    def retryable(self) -> bool:
        return self.kind in ("timeout", "rate_limit", "server", "invalid")


class NotesModel(Protocol):
    model_id: str

    def draft(self, system_instruction: str, contents: str) -> str:
        """Return the raw JSON text, or raise DraftError."""
        ...


def runtime_status() -> str | None:
    return _runtime_status.get("gemini")


def classify(exc: Exception, model: str) -> DraftError:
    """Any exception from a Gemini call -> one DraftError kind. Shared by notes and the assistant."""
    from google.genai import errors

    if isinstance(exc, errors.ClientError):
        if exc.code in (401, 403) or (exc.code == 400 and "API key" in str(exc)):
            _runtime_status["gemini"] = "key rejected"
            return DraftError("rejected", "Gemini rejected the API key")
        if exc.code == 429:
            return DraftError("rate_limit", f"Gemini rate limit ({model})")
        if exc.code == 404:
            return DraftError("unavailable", f"Gemini model not found: {model}")
        return DraftError("invalid", f"Gemini refused the request ({exc.code}): {str(exc)[:160]}")
    if isinstance(exc, errors.ServerError):
        # 503 "high demand" is Google being overloaded, not a problem with the key or the request.
        return DraftError("server", f"Gemini server error ({exc.code}, {model})")
    kind = "timeout" if "timeout" in type(exc).__name__.lower() else "server"
    return DraftError(kind, f"Gemini call failed: {type(exc).__name__}")


def mark_ready() -> None:
    _runtime_status["gemini"] = "ready"


# Circuit breaker: a model that just said "overloaded" (503/429) is skipped for a while, so the next
# request goes straight to the fallback instead of waiting for the same refusal again.
COOL_DOWN_SECONDS = 120
_cooling: dict[str, float] = {}


def usable(models: list[str]) -> list[str]:
    import time
    now = time.monotonic()
    ready = [m for m in models if _cooling.get(m, 0) <= now]
    return ready or models[-1:]          # everything cooling: still try the last one


def cool(model: str, err: "DraftError") -> None:
    import time
    if err.kind in ("server", "rate_limit", "timeout"):
        _cooling[model] = time.monotonic() + COOL_DOWN_SECONDS


class GeminiClient:
    """Tries the main model; if Google says it is overloaded, rate-limited or erroring, tries the fallback model."""

    def __init__(self, api_key: str, model_id: str, timeout_seconds: int, fallback_model: str | None = None) -> None:
        from google import genai
        from google.genai import types

        self.model_id = model_id                 # updated to the model that actually answered
        self._models = [model_id] + ([fallback_model] if fallback_model and fallback_model not in ("none", model_id) else [])
        self._types = types
        self._client = genai.Client(api_key=api_key,
                                    http_options=types.HttpOptions(timeout=timeout_seconds * 1000))  # milliseconds

    def draft(self, system_instruction: str, contents: str) -> str:
        last: DraftError | None = None
        for model in usable(self._models):
            try:
                text = self._draft_once(model, system_instruction, contents)
                self.model_id = model
                return text
            except DraftError as exc:
                cool(model, exc)
                last = exc
                if exc.kind not in ("server", "rate_limit", "unavailable"):
                    raise                         # bad key, timeout, blocked, invalid: another model won't help
        if last is None:                  # unreachable: at least one model is always tried
            raise RuntimeError("no model was tried")
        raise last

    def _draft_once(self, model: str, system_instruction: str, contents: str) -> str:
        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_json_schema=gemini_schema(),
        )
        try:
            response = self._client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as exc:  # API errors, network errors and timeouts
            raise classify(exc, model) from exc

        mark_ready()
        text = getattr(response, "text", None)
        if not text:
            feedback = getattr(response, "prompt_feedback", None)
            reason = getattr(feedback, "block_reason", None) if feedback else None
            raise DraftError("blocked", f"Gemini returned no text{f' (blocked: {reason})' if reason else ''}")
        return text
