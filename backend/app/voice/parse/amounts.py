"""Steps 4-5 of understanding: attach a type to each number and pick the best alternative.

"सौ बचत, पाँच सौ किस्त"            -> clear: savings 100, repayment 500
"बचत सौ, किस्त डेढ़ सौ"              -> clear: savings 100, repayment 150
"₹150 किश्त है और बजट ₹250"         -> clear: repayment 150, savings 250 (real Chrome output)
"पाँच सौ"                           -> only_total: 500 (ask how it splits)
"सौ बचत, दो सौ बचत"                 -> two_speakers (two different savings)
"सौ बचत, पचास एक्स्ट्रा बचत"          -> clear: savings 100, voluntary 50 ("extra" makes it voluntary)
"सौ बचत, बीस रुपये पासबुक फीस"       -> clear: savings 100, other 20 (another receipt)
""                                  -> too_noisy

No AI here and no money maths: this only reads the sentence. Validation
against the member's loan happens in app/ledger/engine.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Iterable, Sequence

from .normalize import DEFAULT_LANGUAGE, check_language, lexicon, tokenize, word_set
from .numbers import NumberSpan, find_numbers

MAX_AMOUNT = 50_000          # whole rupees, per the guide's validation rule
KEYWORD_WINDOW = 3           # a keyword must be within 3 meaningful words of its number
LOW_CONFIDENCE = 0.7         # Chrome's 0 means "unknown", not low

CLEAR, ONLY_TOTAL, UNCLEAR, TWO_SPEAKERS, TOO_NOISY = (
    "clear", "only_total", "unclear", "two_speakers", "too_noisy")
TURN_FIELDS = ("savings", "repayment", "fine")          # what a meeting turn records today
FIELDS = (*TURN_FIELDS, "voluntary", "other")            # voluntary savings, other receipts (fees and the like)


@dataclass
class AmountsResult:
    kind: str
    savings: int | None = None
    repayment: int | None = None
    fine: int | None = None
    voluntary: int | None = None
    other: int | None = None
    total: int | None = None
    warnings: list[str] = field(default_factory=list)
    transcript: str = ""

    def amounts(self) -> dict[str, int]:
        return {f: getattr(self, f) for f in FIELDS if getattr(self, f) is not None}

    @property
    def valid(self) -> bool:
        return self.kind in (CLEAR, ONLY_TOTAL)


@lru_cache(maxsize=1)
def _field_words() -> dict[str, frozenset[str]]:
    return {f: word_set(lexicon()["fields"][f]) for f in FIELDS}


@lru_cache(maxsize=1)
def _fillers() -> frozenset[str]:
    return word_set(lexicon()["fillers"])


def field_of(token: str) -> str | None:
    for name, words in _field_words().items():
        if token in words:
            return name
    return None


def _distance(tokens: list[str], a: int, b: int) -> int:
    """Words between positions a < b, not counting fillers like रुपये / है / और."""
    lo, hi = min(a, b), max(a, b)
    return 1 + sum(1 for t in tokens[lo + 1:hi] if t not in _fillers())


def _keywords(tokens: list[str]) -> list[tuple[int, str]]:
    """Field words and their positions. A voluntary word next to a savings word ("एक्स्ट्रा बचत")
    is one keyword: voluntary."""
    found = [(i, f) for i, t in enumerate(tokens) if (f := field_of(t))]
    voluntary = {i for i, f in found if f == "voluntary"}
    return [(i, f) for i, f in found if not (f == "savings" and (i - 1 in voluntary or i + 1 in voluntary))]


def _assign_fields(tokens: list[str], spans: list[NumberSpan]) -> list[str | None]:
    """Give each number the keyword next to it.

    Keywords sit in the gaps around numbers. A gap with two keywords is split:
    the left number takes the nearer one, the right number the other
    ("₹150 किश्त है और बजट ₹250"). A gap with one keyword is shared, and
    the sentence's own order breaks the tie: if it starts with a keyword
    ("बचत सौ, किस्त डेढ़ सौ") numbers take the keyword on their left,
    otherwise ("सौ बचत, पाँच सौ किस्त") the one on their right.
    """
    keywords = _keywords(tokens)
    n = len(spans)
    # gaps[g] = keywords between number g-1 and number g (gap 0 = before the first number)
    gaps: list[list[tuple[int, str]]] = [[] for _ in range(n + 1)]
    for pos, f in keywords:
        g = sum(1 for s in spans if s.end < pos)
        gaps[g].append((pos, f))

    assigned: list[str | None] = [None] * n
    used: set[int] = set()

    def near(span_idx: int, kw: tuple[int, str]) -> bool:
        s = spans[span_idx]
        edge = s.end if kw[0] > s.end else s.start
        return _distance(tokens, edge, kw[0]) <= KEYWORD_WINDOW

    def take(span_idx: int, kw: tuple[int, str]) -> bool:
        if assigned[span_idx] is None and kw[0] not in used and near(span_idx, kw):
            assigned[span_idx] = kw[1]
            used.add(kw[0])
            return True
        return False

    # Gaps between two numbers that hold 2+ keywords: split them.
    for g in range(1, n):
        if len(gaps[g]) >= 2:
            take(g - 1, gaps[g][0])
            take(g, gaps[g][-1])

    keyword_first = bool(gaps[0])
    for i in range(n):
        left = gaps[i][-1] if gaps[i] else None        # nearest keyword on the left
        right = gaps[i + 1][0] if gaps[i + 1] else None  # nearest keyword on the right
        order = (left, right) if keyword_first else (right, left)
        for kw in order:
            if kw is not None and take(i, kw):
                break
    return assigned


def _member_mentions(tokens: list[str], members: Sequence[Iterable[str]]) -> int:
    """How many different members are named in the sentence."""
    present = set(tokens)
    return sum(1 for aliases in members
               if any(set(t.split()) <= present for t in (" ".join(tokenize(a)) for a in aliases)))


def parse_amounts(text: str, members: Sequence[Iterable[str]] = (), lang: str = DEFAULT_LANGUAGE) -> AmountsResult:
    """Read one transcript. `members` is a list of alias lists, to spot two people talking."""
    check_language(lang)
    tokens = tokenize(text)
    result = AmountsResult(kind=UNCLEAR, transcript=text or "")
    if not tokens:
        result.kind = TOO_NOISY
        return result
    if members and _member_mentions(tokens, members) > 1:
        result.kind = TWO_SPEAKERS
        result.warnings.append("two_names")
        return result

    spans, warnings = find_numbers(tokens)
    result.warnings.extend(warnings)
    if not spans:
        result.warnings.append("no_number")
        return result
    if any(s.value > MAX_AMOUNT for s in spans):
        result.warnings.append("out_of_range")
        return result

    fields = _assign_fields(tokens, spans)
    found: dict[str, set[int]] = {f: set() for f in FIELDS}
    untyped: list[int] = []
    for span, f in zip(spans, fields):
        if f is None:
            untyped.append(span.value)
        else:
            found[f].add(span.value)

    if len(found["savings"]) > 1:
        result.kind = TWO_SPEAKERS
        result.warnings.append("two_savings_amounts")
        return result
    for f in FIELDS[1:]:
        if len(found[f]) > 1:
            result.warnings.append(f"conflicting_{f}")
            return result

    for f in FIELDS:
        if found[f]:
            setattr(result, f, next(iter(found[f])))
    typed = result.amounts()

    if warnings:                      # e.g. "साढ़े तीन" with no सौ: never guess money
        return result
    if not typed:
        if len(untyped) == 1:
            result.kind, result.total = ONLY_TOTAL, untyped[0]
        else:
            result.warnings.append("several_numbers_no_keyword")
        return result
    if untyped:
        result.warnings.append("number_without_keyword")
        return result
    result.kind = CLEAR
    result.total = sum(typed.values())
    return result


@dataclass(frozen=True)
class Alternative:
    text: str
    confidence: float = 0.0


def parse_best(alternatives: Sequence[Alternative], members: Sequence[Iterable[str]] = (),
               lang: str = DEFAULT_LANGUAGE) -> AmountsResult:
    """Use the first alternative that makes a valid result; flag sound-alikes and low confidence.

    Chrome returns up to five guesses. If two valid guesses disagree on an
    amount (सौ vs साठ), the result carries a "sound_alike" warning so the
    read-back can go slowly and highlight the amount.
    """
    if not alternatives:
        return AmountsResult(kind=TOO_NOISY)
    parsed = [(alt, parse_amounts(alt.text, members, lang)) for alt in alternatives]
    valid = [(alt, r) for alt, r in parsed if r.valid]
    if not valid:
        return parsed[0][1]
    alt, best = valid[0]
    key = (best.savings, best.repayment, best.fine, best.voluntary, best.other, best.total)
    if any((r.savings, r.repayment, r.fine, r.voluntary, r.other, r.total) != key for _, r in valid[1:]):
        best.warnings.append("sound_alike")
    if 0 < alt.confidence < LOW_CONFIDENCE:
        best.warnings.append("low_confidence")
        if best.kind == CLEAR:
            best.kind = UNCLEAR       # keep the amounts as the guess for "मैंने शायद ___ सुना"
    return best
