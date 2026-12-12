"""Sarvam AI, the hosted back-up for listening and the server's voice for speaking.

Listening: POST /speech-to-text (multipart: file, model saaras:v4, language_code hi-IN), for
audio under 30 seconds. It returns one transcript and no confidence, so the confidence is 0.0
("unknown", as with Chrome). Speaking: POST /text-to-speech (JSON: text, language_code, model,
speaker, pace) returns base64 WAV in "audios". The key goes in the api-subscription-key header.
"""

from __future__ import annotations

import base64
import binascii

import httpx

from ..parse.amounts import Alternative
from .base import Audio, ProviderError, call, client, json_of

BASE_URL = "https://api.sarvam.ai"
STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "mayura:v1"     # Marathi and ten more; modes and speaker gender (docs.sarvam.ai, translate)
NAME = "sarvam"


class Sarvam:
    name = NAME

    def __init__(self, api_key: str, timeout: float = 15.0, transport: httpx.BaseTransport | None = None) -> None:
        if not api_key:
            raise ProviderError(NAME, "rejected", "sarvam: key not set")
        self._headers = {"api-subscription-key": api_key}
        self._timeout, self._transport = timeout, transport

    def transcribe(self, audio: Audio, speech_code: str) -> list[Alternative]:
        data = {"model": STT_MODEL, "language_code": speech_code, "mode": "transcribe"}
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(
                f"{BASE_URL}/speech-to-text", headers=self._headers, data=data,
                files={"file": (audio.filename, audio.data, audio.content_type)}))
        text = json_of(NAME, response).get("transcript")
        if not isinstance(text, str):
            raise ProviderError(NAME, "invalid", "sarvam: no transcript in the answer")
        return [Alternative(text.strip(), 0.0)] if text.strip() else []

    def synthesize(self, text: str, speech_code: str, model: str, speaker: str, pace: float = 1.0,
                   codec: str = "wav") -> bytes:
        body = {"text": text, "language_code": speech_code, "model": model, "speaker": speaker,
                "pace": pace, "output_audio_codec": codec}
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(f"{BASE_URL}/text-to-speech", headers=self._headers, json=body))
        audios = json_of(NAME, response).get("audios")
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise ProviderError(NAME, "invalid", "sarvam: no audio in the answer")
        try:
            return b"".join(base64.b64decode(a, validate=True) for a in audios)
        except (binascii.Error, ValueError) as exc:
            raise ProviderError(NAME, "invalid", "sarvam: audio was not base64") from exc

    def translate(self, text: str, source: str, target: str) -> str:
        """POST /translate with mayura:v1, everyday speech, a woman speaking (Sakhi): her verbs agree."""
        body = {"input": text, "source_language_code": source, "target_language_code": target, "model": TRANSLATE_MODEL,
                "mode": "modern-colloquial", "speaker_gender": "Female", "numerals_format": "international"}
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(f"{BASE_URL}/translate", headers=self._headers, json=body))
        out = json_of(NAME, response).get("translated_text")
        if not isinstance(out, str) or not out.strip():
            raise ProviderError(NAME, "invalid", "sarvam: no translation in the answer")
        return out.strip()

    def transliterate(self, text: str, source: str, target: str = "en-IN") -> str:
        """POST /transliterate: the same words in another script (Marathi in Roman letters for the screen)."""
        body = {"input": text, "source_language_code": source, "target_language_code": target,
                "numerals_format": "international"}
        with client(self._timeout, self._transport) as http:
            response = call(NAME, lambda: http.post(f"{BASE_URL}/transliterate", headers=self._headers, json=body))
        out = json_of(NAME, response).get("transliterated_text")
        if not isinstance(out, str) or not out.strip():
            raise ProviderError(NAME, "invalid", "sarvam: no transliteration in the answer")
        return out.strip()
