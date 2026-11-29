"""Integers into words the hi-IN voice can say, and every sentence the app speaks.

4550 -> "चार हज़ार पाँच सौ पचास" (spoken) and "₹4,550" (shown). Amounts are
always spoken as whole Hindi words, never digit by digit, and every spoken
sentence is built here from phrases_hi.json, so all wording lives in one place.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .normalize import lexicon

PHRASES_FILE = Path(__file__).with_name("phrases_hi.json")
MAX_SPEAKABLE = 99_99_999  # 99 lakh: far above any SHG amount


@dataclass(frozen=True)
class Line:
    speak: str  # Devanagari, for the voice
    show: str   # Roman Hinglish, for the screen


Name = tuple[str, str]  # (devanagari, roman), e.g. ("सुनीता", "Sunita")


def _canonical(entry: str) -> str:
    return entry.split("|")[0]


@lru_cache(maxsize=1)
def _words() -> dict[str, list[str] | dict[str, str]]:
    lex = lexicon()
    return {
        "dev": [_canonical(e) for e in lex["units_devanagari"]],
        "roman": [_canonical(e) for e in lex["units_roman"]],
        "dev_mult": {k: _canonical(v) for k, v in lex["multipliers"].items()},
        "roman_mult": {k: v.split("|")[1] for k, v in lex["multipliers"].items()},
    }


def _to_words(n: int, script: str) -> str:
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"amounts must be whole rupees as int, got {n!r}")
    if not 0 <= n <= MAX_SPEAKABLE:
        raise ValueError(f"amount out of range: {n}")
    w = _words()
    units: list[str] = w[script]  # type: ignore[assignment]
    mult: dict[str, str] = w[f"{script}_mult"]  # type: ignore[assignment]
    if n == 0:
        return units[0]
    if n == 100:
        return mult["100"]  # "सौ", as people say it: "बचत सौ रुपये"
    parts: list[str] = []
    lakh, rest = divmod(n, 1_00_000)
    thousand, rest = divmod(rest, 1000)
    hundred, rest = divmod(rest, 100)
    if lakh:
        parts += [units[lakh], mult["100000"]]
    if thousand:
        parts += [units[thousand], mult["1000"]]
    if hundred:
        parts += [units[hundred], mult["100"]]
    if rest:
        parts.append(units[rest])
    return " ".join(parts)


def to_hindi_words(n: int) -> str:
    """4550 -> 'चार हज़ार पाँच सौ पचास'."""
    return _to_words(n, "dev")


def to_roman_words(n: int) -> str:
    """4550 -> 'chaar hazaar paanch sau pachaas'."""
    return _to_words(n, "roman")


def format_rupees(n: int) -> str:
    """150000 -> '₹1,50,000' (Indian digit grouping)."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"amounts must be whole rupees as int, got {n!r}")
    sign, digits = ("-", str(-n)) if n < 0 else ("", str(n))
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups + [tail])
    return f"{sign}₹{digits}"


@lru_cache(maxsize=1)
def phrases() -> dict[str, dict[str, str]]:
    with PHRASES_FILE.open(encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if not k.startswith("_")}


def say(key: str, *, name: Name | None = None, **values: int | Line) -> Line:
    """Fill a phrase. Ints become Hindi words (speak) and ₹ digits (show)."""
    template = phrases()[key]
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


def heard_amounts(savings: int | None = None, repayment: int | None = None,
                  fine: int | None = None, total: int | None = None) -> Line:
    """'बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये' and its Roman line."""
    parts = [say(f"rb_{field}", amount=amount)
             for field, amount in (("savings", savings), ("repayment", repayment), ("fine", fine))
             if amount is not None]
    if not parts:
        if total is None:
            raise ValueError("nothing to read back")
        return say("rb_only_total", amount=total)
    if len(parts) > 1:
        parts.append(say("rb_total", amount=(savings or 0) + (repayment or 0) + (fine or 0)))
    return Line(", ".join(p.speak for p in parts), ", ".join(p.show for p in parts))


def read_back(name: Name, savings: int | None = None, repayment: int | None = None,
              fine: int | None = None) -> Line:
    """'सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?'"""
    who = say("rb_name", name=name)
    amounts = heard_amounts(savings, repayment, fine)
    question = say("rb_question")
    return Line(f"{who.speak}, {amounts.speak}। {question.speak}",
                f"{who.show}, {amounts.show}. {question.show}")
