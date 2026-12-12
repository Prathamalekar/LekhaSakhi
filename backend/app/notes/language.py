"""`notes_in_language`: the meeting notes read back in her language, for a member who speaks another.

The notes' fixed lines already come from her language's phrase file. Their items (decisions, issues,
action items, discussion, places) are Gemini's Hindi sentences, so when she chose another language
each one is translated by Sarvam (to speak, in her script) and transliterated (to show, in Roman
letters). The stored notes never change: their hash is in the meeting seal. Translations are kept in
memory per text, so a section read again costs nothing. With no Sarvam key, or when Sarvam fails, an
item is said in Hindi, as any line not yet translated is (core.phrases).
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock

from ..core.language import DEFAULT_LANGUAGE
from ..core.phrases import Line
from ..core.settings import READY, Settings
from ..voice.language_pack import language_pack
from ..voice.providers.base import ProviderError

log = logging.getLogger("lekhasakhi.notes")
KEEP = 2000                      # translations kept in memory, oldest dropped first
_kept: "OrderedDict[tuple[str, str], Line]" = OrderedDict()
_lock = Lock()

Translate = Callable[[str], Line]


def translator(provider, language: str) -> Translate:
    """Hindi text -> Line(in her language to speak, Roman to show). Hindi again if anything fails."""
    source = language_pack(DEFAULT_LANGUAGE).speech_code
    target = language_pack(language).speech_code

    def translate(text: str) -> Line:
        text = " ".join((text or "").split())
        if not text:
            return Line(text, text)
        key = (language, text)
        with _lock:
            if key in _kept:
                _kept.move_to_end(key)
                return _kept[key]
        try:
            spoken = provider.translate(text, source, target)
            shown = provider.transliterate(spoken, target)
        except ProviderError as exc:
            log.warning("notes translation failed (%s); said in Hindi", exc.kind)
            return Line(text, text)
        line = Line(spoken, shown)
        with _lock:
            _kept[key] = line
            while len(_kept) > KEEP:
                _kept.popitem(last=False)
        return line

    return translate


def for_language(settings: Settings, language: str) -> Translate | None:
    """The translator for her language, or None: Hindi needs none, and without Sarvam there is none."""
    if language == DEFAULT_LANGUAGE or settings.status("sarvam") != READY:
        return None
    from ..voice.providers.sarvam import Sarvam

    return translator(Sarvam(settings.sarvam_api_key, settings.voice_timeout_seconds), language)


def forget() -> None:
    """Tests: start with nothing kept."""
    with _lock:
        _kept.clear()
