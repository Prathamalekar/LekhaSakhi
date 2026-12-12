"""`dictate`: free speech for notes and discussion, through Wispr Flow or Sarvam.

The text goes into the meeting transcript as discussion. It is never parsed for amounts and never
reaches a turn, so dictated words cannot move money (rule 2).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Sequence

from ..core.errors import fail
from .language_pack import language_pack
from .listen import check_audio
from .providers.base import Audio, ProviderError

MAX_DICTATION_BYTES = 8 * 1024 * 1024
log = logging.getLogger("lekhasakhi.voice")


@dataclass(frozen=True)
class Dictated:
    text: str
    provider: str


def dictate(audio: Audio, language: str = "hi", *, dictators: Sequence) -> Dictated:
    """Audio -> text, for notes only."""
    pack = language_pack(language)
    if not dictators:
        fail("key_not_set", "voice_dictate_not_set", 503)
    check_audio(audio, MAX_DICTATION_BYTES)
    for position, d in enumerate(dictators, start=1):
        try:
            if d.name == "wispr":
                text = d.transcribe(audio, pack.code)
            else:
                alternatives = d.transcribe(audio, pack.speech_code)
                text = alternatives[0].text if alternatives else ""
        except ProviderError as exc:
            log.warning("dictate: provider %d of %d failed (%s)", position, len(dictators), exc.kind)
            continue
        return Dictated(" ".join(text.split()), d.name)
    fail("listen_failed", "voice_listen_failed", 502)
