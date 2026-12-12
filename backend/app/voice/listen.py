"""`listen`: audio to text, as alternatives with a confidence each.

On the phone, sherpa-onnx listens first (the offline app stage); this is the server's half: our own
model (IndicConformer behind SPEECH_SERVER_URL) first, then Sarvam. The first service that hears
something answers. The audio is held in memory for this call only: never stored, never logged.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Protocol, Sequence

from ..core.errors import api_error, fail
from .language_pack import language_pack
from .parse.amounts import Alternative
from .providers.base import Audio, ProviderError

MAX_AUDIO_BYTES = 2 * 1024 * 1024      # about 30 seconds of compressed speech, Sarvam's REST limit
EXPECTS = ("amounts", "yes_no", "field", "one_amount", "cash_count", "balance_question", "notes_action",
           "intent", "member", "free")
log = logging.getLogger("lekhasakhi.voice")


class Listener(Protocol):
    name: str


@dataclass(frozen=True)
class Heard:
    alternatives: list[Alternative]       # best first; confidence 0.0 means "unknown"
    provider: str
    language: str


def check_audio(audio: Audio, max_bytes: int = MAX_AUDIO_BYTES) -> None:
    if not audio.data:
        fail("audio_empty", "voice_audio_empty", 422)
    if len(audio.data) > max_bytes:
        fail("audio_too_long", "voice_audio_too_long", 413)


def _transcribe(listener, audio: Audio, code: str, speech_code: str, expect: str) -> list[Alternative]:
    if listener.name == "server":
        return listener.transcribe(audio, code, expect)
    return listener.transcribe(audio, speech_code)


def listen(audio: Audio, language: str = "hi", expect: str = "amounts", *,
           listeners: Sequence[Listener]) -> Heard:
    """Audio, language and what the app is waiting for -> alternatives with confidence."""
    pack = language_pack(language)
    if expect not in EXPECTS:
        expect = "free"
    if not listeners:                       # first, so the app switches to the phone's own listening at once
        fail("key_not_set", "voice_listen_not_set", 503)
    check_audio(audio)
    answered: Heard | None = None
    for position, listener in enumerate(listeners, start=1):
        started = time.monotonic()
        try:
            alternatives = _transcribe(listener, audio, pack.code, pack.speech_code, expect)
        except ProviderError as exc:
            log.warning("listen: provider %d of %d failed (%s)", position, len(listeners), exc.kind)
            continue
        log.info("listen: provider %d answered in %d ms", position, (time.monotonic() - started) * 1000)
        answered = Heard(alternatives, listener.name, pack.code)
        if alternatives:
            return answered
    if answered is None:
        raise api_error("listen_failed", "voice_listen_failed", 502)
    return answered                         # heard, but nothing in it: "आवाज़ साफ़ नहीं आई"
