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


class GeminiClient:
    def __init__(self, api_key: str, model_id: str, timeout_seconds: int) -> None:
        from google import genai
        from google.genai import types

        self.model_id = model_id
        self._types = types
        self._client = genai.Client(api_key=api_key,
                                    http_options=types.HttpOptions(timeout=timeout_seconds * 1000))  # milliseconds

    def draft(self, system_instruction: str, contents: str) -> str:
        from google.genai import errors

        config = self._types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_json_schema=gemini_schema(),
        )
        try:
            response = self._client.models.generate_content(model=self.model_id, contents=contents, config=config)
        except errors.ClientError as exc:
            if exc.code in (401, 403) or (exc.code == 400 and "API key" in str(exc)):
                _runtime_status["gemini"] = "key rejected"
                raise DraftError("rejected", "Gemini rejected the API key") from exc
            if exc.code == 429:
                raise DraftError("rate_limit", "Gemini rate limit") from exc
            if exc.code == 404:
                raise DraftError("unavailable", f"Gemini model not found: {self.model_id}") from exc
            raise DraftError("invalid", f"Gemini refused the request ({exc.code})") from exc
        except errors.ServerError as exc:
            raise DraftError("server", f"Gemini server error ({exc.code})") from exc
        except Exception as exc:  # network errors and timeouts come from the HTTP library
            name = type(exc).__name__.lower()
            kind = "timeout" if "timeout" in name else "server"
            raise DraftError(kind, f"Gemini call failed: {type(exc).__name__}") from exc

        _runtime_status["gemini"] = "ready"
        text = getattr(response, "text", None)
        if not text:
            feedback = getattr(response, "prompt_feedback", None)
            reason = getattr(feedback, "block_reason", None) if feedback else None
            raise DraftError("blocked", f"Gemini returned no text{f' (blocked: {reason})' if reason else ''}")
        return text
