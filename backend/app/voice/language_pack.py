"""Language packs (`language_pack`): one folder per language under voice/lang/<code>/.

    pack.json      the language's name, script, speech code and voices
    phrases.json   every sentence the app speaks and shows
    lexicon.json   number words, field words, yes and no, intents, spelling variants

Adding a language means adding a folder; nothing in the code names Hindi except the default.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from ..core.errors import fail
from ..core.phrases import LANG_DIR, phrases
from .parse.normalize import lexicon

DEFAULT_LANGUAGE = "hi"
NUMBER_WORD_KEYS = ("units_devanagari", "units_roman", "units_english", "tens_english", "multipliers",
                    "fractions_fixed", "fractions_modifier")


@dataclass(frozen=True)
class LanguagePack:
    code: str
    name: str
    name_roman: str
    script: str
    speech_code: str                              # what speech services call it, e.g. hi-IN
    phrases: dict[str, dict[str, str]]
    lexicon: dict[str, Any]
    voices: dict[str, dict[str, Any]] = field(default_factory=dict)
    default_voice: str = "sakhi"

    @property
    def number_words(self) -> dict[str, Any]:
        return {k: self.lexicon[k] for k in NUMBER_WORD_KEYS if k in self.lexicon}

    def voice(self, name: str | None = None) -> dict[str, Any]:
        chosen = name or self.default_voice
        if chosen not in self.voices:
            fail("voice_unknown", "voice_unknown", 422)
        return self.voices[chosen]


def available_languages() -> list[str]:
    """The languages the app speaks: a pack with its phrases (core.language)."""
    from ..core.language import spoken_languages

    return sorted(spoken_languages())


@lru_cache(maxsize=8)
def language_pack(code: str = DEFAULT_LANGUAGE) -> LanguagePack:
    """Load a language: its phrases, lexicon, number words and voices. Unknown codes are refused."""
    if code not in available_languages():
        fail("language_unknown", "voice_language_unknown", 422)
    with (LANG_DIR / code / "pack.json").open(encoding="utf-8") as f:
        meta = json.load(f)
    return LanguagePack(code=meta["code"], name=meta["name"], name_roman=meta["name_roman"], script=meta["script"],
                        speech_code=meta["speech_code"], phrases=phrases(code), lexicon=lexicon(code),
                        voices={k: {p: c for p, c in v.items() if not p.startswith("_")}   # "_about" notes
                                for k, v in meta.get("voices", {}).items() if not k.startswith("_")},
                        default_voice=meta.get("default_voice", "sakhi"))
