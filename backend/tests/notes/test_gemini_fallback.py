"""The Gemini client falls back to a second model when Google is overloaded (no network: the SDK call is faked)."""

import pytest
from google.genai import errors

from app.notes.gemini_client import DraftError, GeminiClient


class Reply:
    text = '{"ok": true}'


def _client(monkeypatch, outcomes: dict, fallback="gemini-3.5-flash-lite") -> tuple[GeminiClient, list[str]]:
    from app.notes import gemini_client
    monkeypatch.setattr(gemini_client, "_cooling", {})
    client = GeminiClient("fake-key", "gemini-3.8-flash", 30, fallback)
    called: list[str] = []

    def generate_content(*, model, contents, config):
        called.append(model)
        outcome = outcomes[model]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(client._client.models, "generate_content", generate_content)
    return client, called


def overloaded() -> errors.ServerError:
    return errors.ServerError(503, {"error": {"code": 503, "message": "This model is currently experiencing high demand.",
                                              "status": "UNAVAILABLE"}})


def test_overloaded_main_model_falls_back(monkeypatch):
    client, called = _client(monkeypatch, {"gemini-3.8-flash": overloaded(), "gemini-3.5-flash-lite": Reply()})
    assert client.draft("system", "contents") == '{"ok": true}'
    assert called == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
    assert client.model_id == "gemini-3.5-flash-lite"      # drafted_by records the model that answered


def test_both_overloaded_raises_a_retryable_server_error(monkeypatch):
    client, _ = _client(monkeypatch, {"gemini-3.8-flash": overloaded(), "gemini-3.5-flash-lite": overloaded()})
    with pytest.raises(DraftError) as exc:
        client.draft("system", "contents")
    assert exc.value.kind == "server" and exc.value.retryable


def test_rejected_key_does_not_try_the_fallback(monkeypatch):
    bad_key = errors.ClientError(403, {"error": {"code": 403, "message": "API key not valid", "status": "PERMISSION_DENIED"}})
    client, called = _client(monkeypatch, {"gemini-3.8-flash": bad_key, "gemini-3.5-flash-lite": Reply()})
    with pytest.raises(DraftError) as exc:
        client.draft("system", "contents")
    assert exc.value.kind == "rejected" and called == ["gemini-3.8-flash"]


def test_fallback_can_be_turned_off(monkeypatch):
    client, called = _client(monkeypatch, {"gemini-3.8-flash": overloaded()}, fallback="none")
    with pytest.raises(DraftError):
        client.draft("system", "contents")
    assert called == ["gemini-3.8-flash"]


def test_an_overloaded_model_is_skipped_for_a_while(monkeypatch):
    client, called = _client(monkeypatch, {"gemini-3.8-flash": overloaded(), "gemini-3.5-flash-lite": Reply()})
    client.draft("system", "contents")
    client.draft("system", "contents")
    assert called == ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]   # no second wait
