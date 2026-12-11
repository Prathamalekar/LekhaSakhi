"""Every sentence the app speaks, built from a language's phrase file.

Each language's phrases live in its voice pack, app/voice/lang/<code>/phrases.json, and the
number words come from voice/readback.py: `say` imports them when it runs, so core does not
depend on voice at import time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_LANGUAGE = "hi"
LANG_DIR = Path(__file__).resolve().parent.parent / "voice" / "lang"     # one folder per language


@dataclass(frozen=True)
class Line:
    speak: str  # in the language's own script (Devanagari for Hindi), for the voice
    show: str   # Roman Hinglish, for the screen


Name = tuple[str, str]  # (devanagari, roman), e.g. ("सुनीता", "Sunita")


def phrases_file(lang: str = DEFAULT_LANGUAGE) -> Path:
    return LANG_DIR / lang / "phrases.json"


@lru_cache(maxsize=8)
def phrases(lang: str = DEFAULT_LANGUAGE) -> dict[str, dict[str, str]]:
    with phrases_file(lang).open(encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def say(key: str, *, lang: str | None = None, name: Name | None = None, **values: int | Line) -> Line:
    """Fill a phrase in her language (core.language: this request's, or `lang`). Ints become words
    in that language (speak) and ₹ digits (show). A phrase her language does not have yet is said
    whole in Hindi, its numbers too."""
    from ..voice.readback import format_rupees, to_words
    from .language import current, spoken_languages

    lang = lang or current()
    if lang not in spoken_languages():
        raise ValueError(f"no language pack with phrases for {lang!r}")
    template = phrases(lang).get(key) if lang != DEFAULT_LANGUAGE else None
    if template is None:
        lang, template = DEFAULT_LANGUAGE, phrases(DEFAULT_LANGUAGE)[key]
    speak_values: dict[str, str] = {}
    show_values: dict[str, str] = {}
    if name is not None:
        speak_values["name"], show_values["name"] = name
    for k, v in values.items():
        if isinstance(v, Line):
            speak_values[k], show_values[k] = v.speak, v.show
        else:
            speak_values[k], show_values[k] = to_words(v, lang), format_rupees(v)
    return Line(template["speak"].format(**speak_values), template["show"].format(**show_values))


def count_line(n: int) -> Line:
    """A plain count (not rupees) to drop into a phrase: words to speak, digits to show."""
    from ..voice.readback import to_words

    return Line(to_words(n), str(n))
