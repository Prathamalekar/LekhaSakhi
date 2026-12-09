"""Our own listening server: IndicConformer (MIT) self-hosted in India, tried before any paid API.

The contract this adapter speaks, so any model can sit behind it:

    POST <SPEECH_SERVER_URL>/transcribe   multipart: file, language (hi), expect (amounts, yes_no, ...)
    200 {"alternatives": [{"text": "सौ बचत", "confidence": 0.93}, ...]}   confidence 0..1, or 0 if unknown
"""

from __future__ import annotations

import httpx

from ..parse.amounts import Alternative
from .base import Audio, ProviderError, call, client, json_of

NAME = "server"
MAX_ALTERNATIVES = 5


class SpeechServer:
    name = NAME

    def __init__(self, url: str, timeout: float = 15.0, transport: httpx.BaseTransport | None = None) -> None:
        if not url:
            raise ProviderError(NAME, "unavailable", "server: not running")
        self._url, self._timeout, self._transport = url.rstrip("/"), timeout, transport

    def transcribe(self, audio: Audio, language: str, expect: str) -> list[Alternative]:
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(
                f"{self._url}/transcribe", data={"language": language, "expect": expect},
                files={"file": (audio.filename, audio.data, audio.content_type)}))
        items = json_of(NAME, response).get("alternatives")
        if not isinstance(items, list):
            raise ProviderError(NAME, "invalid", "server: no alternatives in the answer")
        out: list[Alternative] = []
        for item in items[:MAX_ALTERNATIVES]:
            text = item.get("text") if isinstance(item, dict) else None
            confidence = item.get("confidence", 0.0) if isinstance(item, dict) else None
            if not isinstance(text, str) or isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
                raise ProviderError(NAME, "invalid", "server: malformed alternative")
            if text.strip():
                out.append(Alternative(text.strip(), min(1.0, max(0.0, float(confidence)))))
        return out
