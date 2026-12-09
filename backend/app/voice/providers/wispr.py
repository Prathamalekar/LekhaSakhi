"""Wispr Flow, for dictated notes and discussion only: never for amounts.

POST https://platform-api.wisprflow.ai/api/v1/dash/api with "Authorization: Bearer <key>" and
JSON {"audio": base64 16 kHz 16-bit mono WAV, "language": ["hi"], "context": {...}}; the answer's
"text" is the transcript. Audio in any other format is refused here, so dictate() falls back to
Sarvam, which takes the browser's own formats.
"""

from __future__ import annotations

import base64

import httpx

from .base import Audio, ProviderError, call, client, json_of

URL = "https://platform-api.wisprflow.ai/api/v1/dash/api"
NAME = "wispr"
WAV_FORMAT = (1, 2, 16_000)        # mono, 16-bit, 16 kHz
MAX_BYTES = 25 * 1024 * 1024


class Wispr:
    name = NAME

    def __init__(self, api_key: str, timeout: float = 30.0, transport: httpx.BaseTransport | None = None) -> None:
        if not api_key:
            raise ProviderError(NAME, "rejected", "wispr: key not set")
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout, self._transport = timeout, transport

    def transcribe(self, audio: Audio, language: str) -> str:
        if audio.wav_format() != WAV_FORMAT or len(audio.data) > MAX_BYTES:
            raise ProviderError(NAME, "invalid", "wispr: needs 16 kHz 16-bit mono WAV")
        body = {"audio": base64.b64encode(audio.data).decode("ascii"), "language": [language],
                "context": {"app": {"type": "other"}, "dictionary_context": []}}
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(URL, headers=self._headers, json=body))
        text = json_of(NAME, response).get("text")
        if not isinstance(text, str):
            raise ProviderError(NAME, "invalid", "wispr: no text in the answer")
        return text.strip()
