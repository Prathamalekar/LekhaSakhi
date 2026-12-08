"""Every sentence the app speaks, built from a language's phrase file.

Moved here from language/speak_numbers.py. The phrase files still live in app/language/
(phrases_<lang>.json) until the voice stage gives each language its own folder, and the
number words still come from language/speak_numbers.py: `say` imports them when it runs,
so core does not depend on language at import time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_LANGUAGE = "hi"
PHRASES_DIR = Path(__file__).resolve().parent.parent / "language"


@dataclass(frozen=True)
class Line:
    speak: str  # in the language's own script (Devanagari for Hindi), for the voice
    show: str   # Roman Hinglish, for the screen


Name = tuple[str, str]  # (devanagari, roman), e.g. ("सुनीता", "Sunita")


def phrases_file(lang: str = DEFAULT_LANGUAGE) -> Path:
    return PHRASES_DIR / f"phrases_{lang}.json"


@lru_cache(maxsize=8)
def phrases(lang: str = DEFAULT_LANGUAGE) -> dict[str, dict[str, str]]:
    with phrases_file(lang).open(encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def say(key: str, *, lang: str = DEFAULT_LANGUAGE, name: Name | None = None, **values: int | Line) -> Line:
    """Fill a phrase. Ints become words (speak) and ₹ digits (show)."""
    if lang != DEFAULT_LANGUAGE:
        raise ValueError(f"only {DEFAULT_LANGUAGE!r} number words exist so far, not {lang!r}")
    from ..language.speak_numbers import format_rupees, to_hindi_words

    template = phrases(lang)[key]
    speak_values: dict[str, str] = {}
    show_values: dict[str, str] = {}
    if name is not None:
        speak_values["name"], show_values["name"] = name
    for k, v in values.items():
        if isinstance(v, Line):
            speak_values[k], show_values[k] = v.speak, v.show
        else:
            speak_values[k], show_values[k] = to_hindi_words(v), format_rupees(v)
    return Line(template["speak"].format(**speak_values), template["show"].format(**show_values))


def count_line(n: int) -> Line:
    """A plain count (not rupees) to drop into a phrase: words to speak, digits to show."""
    from ..language.speak_numbers import to_hindi_words

    return Line(to_hindi_words(n), str(n))
