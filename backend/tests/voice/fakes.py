"""Fake voice services for tests: no network, no keys."""

from __future__ import annotations

import io
import json
import wave

from app.voice.parse.amounts import Alternative
from app.voice.providers.base import ProviderError


def wav(seconds: float = 0.1, rate: int = 16_000, channels: int = 1, width: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\x00" * int(rate * seconds) * width * channels)
    return buf.getvalue()


class FakeListener:
    def __init__(self, name: str, said: list[tuple[str, float]] | None = None, error: str | None = None):
        self.name, self.said, self.error, self.calls = name, said or [], error, []

    def transcribe(self, audio, *args):
        self.calls.append((len(audio.data), args))
        if self.error:
            raise ProviderError(self.name, self.error, f"{self.name}: {self.error}")
        return [Alternative(t, c) for t, c in self.said]


class FakeSpeaker:
    name = "sarvam"

    def __init__(self, error: str | None = None):
        self.error, self.calls = error, []

    def synthesize(self, text, speech_code, model, speaker, pace=1.0):
        self.calls.append((text, speech_code, model, speaker, pace))
        if self.error:
            raise ProviderError(self.name, self.error, "fake")
        return b"RIFF" + text.encode("utf-8")


class FakeDictator:
    def __init__(self, name: str, text: str = "", error: str | None = None):
        self.name, self.text, self.error, self.calls = name, text, error, 0

    def transcribe(self, audio, language):
        self.calls += 1
        if self.error:
            raise ProviderError(self.name, self.error, "fake")
        return self.text if self.name == "wispr" else [Alternative(self.text, 0.0)]


class FakeExtractor:
    """Answers with a fixed JSON object and remembers exactly what it was sent."""
    name = "gemini"

    def __init__(self, answer: dict | str | None = None, error: str | None = None):
        self.answer, self.error, self.sent = answer, error, []

    def extract(self, system_instruction, contents, schema):
        self.sent.append({"system": system_instruction, "contents": contents, "schema": schema})
        if self.error:
            raise ProviderError(self.name, self.error, "fake")
        return self.answer if isinstance(self.answer, str) else json.dumps(self.answer, ensure_ascii=False)


EMPTY_PAYMENT = {"member_name": None, "savings": None, "repayment": None, "fine": None, "voluntary": None, "other": None}
