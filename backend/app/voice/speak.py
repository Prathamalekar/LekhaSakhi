"""`speak`: a line to audio in the warm female "Sakhi" voice.

Fixed prompts (a phrase with no name or amount in it) are kept in memory after the first time, so
"सही है?" is never paid for twice. Lines with a name or an amount are never cached: they are
spoken for one person once. On the phone, pre-recorded clips do this job (the offline app stage).
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from ..core.errors import api_error, fail
from .language_pack import language_pack
from .providers.base import ProviderError

MAX_TEXT = 500                 # one spoken line; Sarvam allows 2,500
CACHE_SIZE = 256
MIMES = {"wav": "audio/wav", "mp3": "audio/mpeg"}    # mp3: a WhatsApp voice note
MIN_PACE, MAX_PACE = 0.5, 2.0
log = logging.getLogger("lekhasakhi.voice")

_cache: "OrderedDict[tuple, bytes]" = OrderedDict()
_lock = Lock()


@dataclass(frozen=True)
class Spoken:
    audio: bytes
    mime: str
    provider: str
    voice: str
    cached: bool


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def speak(text: str, language: str = "hi", voice: str | None = None, *, speaker, fixed: bool = False,
          pace: float = 1.0, codec: str = "wav") -> Spoken:
    """Line, language and voice -> audio (WAV, or MP3). `fixed` marks a fixed prompt that may be cached."""
    pack = language_pack(language)
    text = " ".join((text or "").split())
    if not text:
        fail("text_empty", "voice_audio_empty", 422)
    if len(text) > MAX_TEXT:
        fail("text_too_long", "voice_text_too_long", 422)
    if not MIN_PACE <= pace <= MAX_PACE:
        fail("pace_out_of_range", "voice_pace_range", 422)
    name = voice or pack.default_voice
    settings = pack.voice(name).get("sarvam")
    if not settings:
        fail("voice_unknown", "voice_unknown", 422)
    mime = MIMES[codec]
    key = (pack.code, name, round(pace, 2), codec, text)
    if fixed:
        with _lock:
            if key in _cache:
                _cache.move_to_end(key)
                return Spoken(_cache[key], mime, "cache", name, True)
    if speaker is None:
        raise api_error("key_not_set", "voice_speak_not_set", 503)
    try:
        audio = (speaker.synthesize(text, pack.speech_code, settings["model"], settings["speaker"], pace)
                 if codec == "wav" else
                 speaker.synthesize(text, pack.speech_code, settings["model"], settings["speaker"], pace, codec=codec))
    except ProviderError as exc:
        log.warning("speak: the voice provider failed (%s)", exc.kind)
        fail("speak_failed", "voice_speak_failed", 502)
    if fixed:
        with _lock:
            _cache[key] = audio
            while len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
    return Spoken(audio, mime, speaker.name, name, False)
