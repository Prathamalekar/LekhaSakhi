"""What every voice adapter shares: the audio it is given and the one error it raises."""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

import httpx

# kind: timeout | rejected (bad key) | rate_limit | server | invalid (bad request or answer) | unavailable
RETRY_ELSEWHERE = ("timeout", "rate_limit", "server", "unavailable", "invalid", "rejected")


class ProviderError(Exception):
    def __init__(self, provider: str, kind: str, message: str) -> None:
        super().__init__(message)
        self.provider, self.kind = provider, kind


@dataclass(frozen=True)
class Audio:
    """One recording, held in memory only for the length of the request."""
    data: bytes
    filename: str = "audio.wav"
    content_type: str = "audio/wav"

    def wav_format(self) -> tuple[int, int, int] | None:
        """(channels, bytes per sample, sample rate) for a WAV file, else None."""
        if not self.data.startswith(b"RIFF") or self.data[8:12] != b"WAVE":
            return None
        try:
            with wave.open(io.BytesIO(self.data)) as w:
                return w.getnchannels(), w.getsampwidth(), w.getframerate()
        except (wave.Error, EOFError):
            return None


def client(timeout: float, transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(timeout=timeout, transport=transport)


def call(provider: str, send) -> httpx.Response:
    """Run one HTTP call and turn every failure into a ProviderError (never the key, never the body)."""
    try:
        response = send()
    except httpx.TimeoutException as exc:
        raise ProviderError(provider, "timeout", f"{provider}: timed out") from exc
    except httpx.HTTPError as exc:
        raise ProviderError(provider, "unavailable", f"{provider}: {type(exc).__name__}") from exc
    status = response.status_code
    if status in (401, 403):
        raise ProviderError(provider, "rejected", f"{provider}: key rejected ({status})")
    if status == 429:
        raise ProviderError(provider, "rate_limit", f"{provider}: rate limited")
    if status >= 500:
        raise ProviderError(provider, "server", f"{provider}: server error ({status})")
    if status >= 400:
        raise ProviderError(provider, "invalid", f"{provider}: refused the request ({status})")
    return response


def json_of(provider: str, response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError as exc:
        raise ProviderError(provider, "invalid", f"{provider}: answer was not JSON") from exc
    if not isinstance(body, dict):
        raise ProviderError(provider, "invalid", f"{provider}: unexpected answer")
    return body
