"""Step 3 of understanding: find spoken numbers in a token list and read them as integers.

Handles digits ("100", "1,500", "₹150"), Hindi in Devanagari and Roman
("पाँच सौ पचास", "paanch sau pachaas"), English ("five hundred"), mixed
("2 हज़ार"), and fractions (डेढ़ सौ 150, ढाई सौ 250, साढ़े तीन सौ 350,
सवा सौ 125, पौने दो सौ 175). Fractions are kept in quarters so every step
is integer maths: no floating point anywhere in the money path.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .normalize import DEFAULT_LANGUAGE, check_language, lexicon, normalize_word, tokenize, word_set

UNIT, MULT, FRAC_FIXED, FRAC_MOD, CONNECTOR = "unit", "mult", "frac_fixed", "frac_mod", "connector"
# Quarters added by each modifier: साढ़े n = n + 2/4, सवा n = n + 1/4, पौने n = n - 1/4.
_MODIFIER_QUARTERS = {"sadhe": 2, "sava": 1, "paune": -1}


@dataclass(frozen=True)
class NumberSpan:
    value: int
    start: int  # index of the first token of this number
    end: int    # index of the last token (inclusive)


@dataclass(frozen=True)
class _Word:
    kind: str
    value: int | str
    english_tens: bool = False


@lru_cache(maxsize=1)
def _vocabulary() -> dict[str, _Word]:
    lex = lexicon()
    vocab: dict[str, _Word] = {}

    def add(token: str, word: _Word) -> None:
        existing = vocab.get(token)
        if existing is not None and existing != word:
            raise ValueError(f"lexicon collision: {token!r} is both {existing} and {word}")
        vocab[token] = word

    for script in ("units_devanagari", "units_roman"):
        for value, entry in enumerate(lex[script]):
            for tok in word_set(entry):
                add(tok, _Word(UNIT, value))
    for word, value in lex["units_english"].items():
        add(normalize_word(word), _Word(UNIT, value))
    for word, value in lex["tens_english"].items():
        add(normalize_word(word), _Word(UNIT, value, english_tens=True))
    for value, entry in lex["multipliers"].items():
        for tok in word_set(entry):
            add(tok, _Word(MULT, int(value)))
    for quarters, entry in lex["fractions_fixed"].items():
        for tok in word_set(entry):
            add(tok, _Word(FRAC_FIXED, int(quarters)))
    for name, entry in lex["fractions_modifier"].items():
        for tok in word_set(entry):
            add(tok, _Word(FRAC_MOD, name))
    for word in lex["english_connectors"]:
        add(normalize_word(word), _Word(CONNECTOR, 0))
    return vocab


def classify(token: str) -> _Word | None:
    if token.isdigit():
        return _Word(UNIT, int(token))
    return _vocabulary().get(token)


class _Builder:
    """Accumulates one number, Indian style: total holds lakh/thousand parts, current the rest."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.total = 0
        self.current = 0
        self.start: int | None = None
        self.end: int | None = None
        self.last: _Word | None = None
        self.quarters: int | None = None   # pending fraction waiting for सौ/हज़ार/लाख
        self.modifier: str | None = None   # pending साढ़े/सवा/पौने waiting for a number

    @property
    def active(self) -> bool:
        return self.start is not None

    def touch(self, i: int, word: _Word) -> None:
        if self.start is None:
            self.start = i
        self.end = i
        self.last = word


def find_numbers(tokens: list[str], lang: str = DEFAULT_LANGUAGE) -> tuple[list[NumberSpan], list[str]]:
    """Return every number in the tokens, plus warnings (e.g. a fraction with no सौ after it)."""
    check_language(lang)
    spans: list[NumberSpan] = []
    warnings: list[str] = []
    b = _Builder()

    def flush() -> None:
        if not b.active:
            return
        if b.quarters is not None or b.modifier is not None:
            warnings.append("fraction_without_multiplier")  # e.g. "साढ़े तीन" = 3.5 rupees
        else:
            spans.append(NumberSpan(b.total + b.current, b.start, b.end))  # type: ignore[arg-type]
        b.reset()

    for i, tok in enumerate(tokens):
        word = classify(tok)
        if word is None:
            flush()
            continue

        if word.kind == CONNECTOR:
            # "one hundred and fifty": skip "and" only right after a multiplier.
            if not (b.active and b.last is not None and b.last.kind == MULT):
                flush()
            continue

        if word.kind == UNIT:
            n = int(word.value)
            if b.modifier is not None:                      # साढ़े तीन ...
                b.quarters = 4 * n + _MODIFIER_QUARTERS[b.modifier]
                b.modifier = None
                b.touch(i, word)
                continue
            if b.quarters is not None:                      # "डेढ़ पाँच": not a number we know
                flush()
            elif b.last is not None and b.last.kind == UNIT:
                if not (b.last.english_tens and n < 10 and not word.english_tens):
                    flush()                                 # two numbers side by side: "पाँच सात"
            b.current += n
            b.touch(i, word)
            continue

        if word.kind == MULT:
            m = int(word.value)
            if b.modifier is not None:                      # "सवा सौ" = 1¼ × 100
                b.quarters = 4 + _MODIFIER_QUARTERS[b.modifier]
                b.modifier = None
            if b.quarters is not None:
                quarters_value = b.quarters * m
                b.quarters = None
                if quarters_value % 4:
                    warnings.append("fraction_not_whole_rupees")
                    b.touch(i, word)
                    b.reset()
                    continue
                part = quarters_value // 4
                if m == 100:
                    b.current += part
                else:
                    b.total += part                         # डेढ़ हज़ार = 1500
                    b.current = 0
            elif m == 100:
                if b.current >= 100:                        # "पाँच सौ सौ": start a new number
                    flush()
                b.current = (b.current or 1) * 100
            else:
                b.total += (b.current or 1) * m
                b.current = 0
            b.touch(i, word)
            continue

        if word.kind == FRAC_FIXED:
            if b.active and b.last is not None and b.last.kind == UNIT:
                flush()
            b.quarters = int(word.value)
            b.touch(i, word)
            continue

        if word.kind == FRAC_MOD:
            if b.active and b.last is not None and b.last.kind == UNIT:
                flush()
            b.modifier = str(word.value)
            b.touch(i, word)
            continue

    flush()
    return spans, warnings


def parse_number(text: str) -> int | None:
    """The single number in a phrase, or None if there is none or more than one."""
    spans, warnings = find_numbers(tokenize(text))
    if len(spans) != 1 or warnings:
        return None
    return spans[0].value
