"""Step 1 of understanding: turn a raw transcript into clean, comparable tokens.

The same function runs on the transcript AND on every lexicon entry when the
lexicon loads, so both sides always agree. That is why the lexicon does not
need to list हाँ and हां, ज़ and ज, or "paanch" and "panch" separately.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

LANG_DIR = Path(__file__).resolve().parent.parent / "lang"      # voice/lang/<code>/lexicon.json
DEFAULT_LANGUAGE = "hi"
# Languages whose number, fraction and field rules are written and pass their corpus. A new
# language adds its folder first, then joins this list once tests/voice passes for it.
PARSER_LANGUAGES = ("hi",)

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_CHANDRABINDU, _ANUSVARA, _VISARGA, _NUKTA = "ँ", "ं", "ः", "़"
_ZERO_WIDTH = re.compile("[​‌‍]")
_DIGIT_GROUP_COMMA = re.compile(r"(?<=\d),(?=\d)")
_ZERO_DECIMALS = re.compile(r"(\d+)\.0+\b")
_DIGIT_THEN_OTHER = re.compile(r"(\d)(?=[^\d\s])")
_OTHER_THEN_DIGIT = re.compile(r"(?<=[^\d\s])(\d)")
# Keep ASCII letters, digits and Devanagari letters/marks; everything else
# (punctuation, ₹, the danda ।) becomes a space.
_NOT_WORD = re.compile(r"[^0-9a-zऀ-ॣ०-ॿ]+")
_ROMAN = re.compile(r"^[a-z]+$")


def squash_roman(token: str) -> str:
    """Fold common Roman-Hindi spelling differences into one form.

    paanch/panch, chaar/char, teen/tin, sattar/satar, chhah/cha, hazaar/hajar
    all become the same string. Applied identically to the lexicon, so it
    only has to be consistent, not linguistically perfect.
    """
    s = token.replace("ee", "i").replace("oo", "u").replace("ou", "au")
    s = s.replace("w", "v").replace("z", "j").replace("q", "k")
    s = s.replace("chh", "ch").replace("chch", "ch")
    s = re.sub(r"(.)\1+", r"\1", s)  # collapse doubled letters: aa->a, tt->t
    if len(s) > 2 and s.endswith("h") and s[-2] in "aeiou":
        s = s[:-1]  # satrah -> satra, chhah -> cha
    return s


def _clean(text: str) -> str:
    s = unicodedata.normalize("NFC", text)
    s = s.translate(_DEVANAGARI_DIGITS)
    s = _ZERO_WIDTH.sub("", s)
    s = _DIGIT_GROUP_COMMA.sub("", s)          # 1,500 and 1,50,000 -> plain digits
    s = _ZERO_DECIMALS.sub(r"\1", s)            # 150.00 -> 150
    s = _DIGIT_THEN_OTHER.sub(r"\1 ", s)        # ₹150किस्त -> ₹150 किस्त
    s = _OTHER_THEN_DIGIT.sub(r" \1", s)
    s = s.replace(_CHANDRABINDU, _ANUSVARA)     # हाँ -> हां
    s = s.replace(_NUKTA, "").replace(_VISARGA, "")  # ज़ -> ज, छः -> छ
    s = s.lower()
    return _NOT_WORD.sub(" ", s)


def _token(raw: str, variants: dict[str, str]) -> str:
    tok = squash_roman(raw) if _ROMAN.match(raw) else raw
    return variants.get(tok, tok)


def tokenize(text: str) -> list[str]:
    """Clean a transcript and split it into normalised tokens."""
    variants = _variants()
    return [_token(raw, variants) for raw in _clean(text or "").split()]


def check_language(lang: str) -> None:
    """Refuse a language the parsers can't read yet (spoken reason: "यह भाषा अभी नहीं है")."""
    if lang not in PARSER_LANGUAGES:
        from ...core.errors import fail
        fail("language_unknown", "voice_language_unknown", 422)


def normalize(text: str, lang: str = DEFAULT_LANGUAGE) -> list[str]:
    """`normalize`: text in a language -> clean, comparable tokens."""
    check_language(lang)
    return tokenize(text)


def normalize_text(text: str) -> str:
    return " ".join(tokenize(text))


def normalize_word(word: str) -> str:
    """Normalise one lexicon entry (may be several words, e.g. 'तीन सौ')."""
    return normalize_text(word)


@lru_cache(maxsize=8)
def lexicon(lang: str = DEFAULT_LANGUAGE) -> dict:
    """The language pack's lexicon: number words, field words, yes and no, variants, intents."""
    with (LANG_DIR / lang / "lexicon.json").open(encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _variants() -> dict[str, str]:
    # Variants are normalised without the variant step itself, to avoid recursion.
    out: dict[str, str] = {}
    for src, dst in lexicon()["variants"].items():
        src_tok = " ".join(_raw_tokens(src))
        dst_tok = " ".join(_raw_tokens(dst))
        out[src_tok] = dst_tok
    return out


def _raw_tokens(text: str) -> list[str]:
    return [squash_roman(t) if _ROMAN.match(t) else t for t in _clean(text).split()]


def word_set(entry: str) -> frozenset[str]:
    """A '|'-separated lexicon entry as a set of normalised tokens."""
    return frozenset(normalize_word(w) for w in entry.split("|") if w.strip())
