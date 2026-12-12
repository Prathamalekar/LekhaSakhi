"""`to_words` and `read_back`: integers into words the voice can say, and the confirmation lines.

4550 -> "चार हज़ार पाँच सौ पचास" (spoken) and "₹4,550" (shown). Amounts are
always spoken as whole Hindi words, never digit by digit, and every spoken
sentence is built from phrases_hi.json by app.core.phrases.say, so all wording lives in one place.
"""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Any

from ..core.phrases import Line, Name, say
from .parse.normalize import DEFAULT_LANGUAGE, check_language, lexicon


def check_spoken(lang: str) -> None:
    """Refuse a language the app cannot speak (no pack or no phrases)."""
    from ..core.language import spoken_languages

    if lang not in spoken_languages():
        from ..core.errors import fail
        fail("language_unknown", "voice_language_unknown", 422)

MAX_SPEAKABLE = 99_99_999  # 99 lakh: far above any SHG amount


def _canonical(entry: str) -> str:
    return entry.split("|")[0]


@lru_cache(maxsize=8)
def _words(lang: str = DEFAULT_LANGUAGE) -> dict[str, Any]:
    lex = lexicon(lang)
    alone = lex.get("hundred_alone")     # Marathi says 100 as "शंभर" and 200 as "दोनशे" (joined)
    return {
        "dev": [_canonical(e) for e in lex["units_devanagari"]],
        "roman": [_canonical(e) for e in lex["units_roman"]],
        "dev_mult": {k: _canonical(v) for k, v in lex["multipliers"].items()},
        "roman_mult": {k: v.split("|")[1] for k, v in lex["multipliers"].items()},
        "dev_alone": _canonical(alone) if alone else None,
        "roman_alone": alone.split("|")[1] if alone else None,
        "joined": bool(lex.get("hundreds_joined")),
        "dev_months": [_canonical(m) for m in lex.get("months_devanagari", MONTHS_HI)],
    }


def _to_words(n: int, script: str, lang: str = DEFAULT_LANGUAGE) -> str:
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError(f"amounts must be whole rupees as int, got {n!r}")
    if not 0 <= n <= MAX_SPEAKABLE:
        raise ValueError(f"amount out of range: {n}")
    w = _words(lang)
    units: list[str] = w[script]
    mult: dict[str, str] = w[f"{script}_mult"]
    if n == 0:
        return units[0]
    if n == 100:
        return w[f"{script}_alone"] or mult["100"]  # "सौ", as people say it: "बचत सौ रुपये"
    parts: list[str] = []
    lakh, rest = divmod(n, 1_00_000)
    thousand, rest = divmod(rest, 1000)
    hundred, rest = divmod(rest, 100)
    if lakh:
        parts += [units[lakh], mult["100000"]]
    if thousand:
        parts += [units[thousand], mult["1000"]]
    if hundred and w["joined"]:
        parts.append(units[hundred] + mult["100"])     # "दोनशे", "पाचशे"
    elif hundred:
        parts += [units[hundred], mult["100"]]
    if rest:
        parts.append(units[rest])
    return " ".join(parts)


def to_words(n: int, lang: str | None = None, *, roman: bool = False) -> str:
    """`to_words`: a whole number in her language's words (4550 -> 'चार हज़ार पाँच सौ पचास'), or in
    Roman letters with roman=True. `lang`: this request's language (core.language) unless given."""
    from ..core.language import current

    lang = lang or current()
    check_spoken(lang)
    return _to_words(n, "roman" if roman else "dev", lang)


def to_hindi_words(n: int) -> str:
    """4550 -> 'चार हज़ार पाँच सौ पचास', always in Hindi (the parser's fixtures)."""
    return _to_words(n, "dev")


def to_roman_words(n: int) -> str:
    """4550 -> 'chaar hazaar paanch sau pachaas'."""
    return _to_words(n, "roman")


MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def date_line(day: date | str, *, year: bool = False) -> Line:
    """A date as she hears it ("आठ दिसंबर") and sees it ("8 Dec"); with `year`, for a date that may
    fall in another year (a goal's target, a cut-off), "आठ दिसंबर दो हज़ार उनतीस" and "8 Dec 2029"."""
    from ..core.language import current

    d = date.fromisoformat(day) if isinstance(day, str) else day
    lang = current()
    speak = f"{to_words(d.day, lang)} {_words(lang)['dev_months'][d.month - 1]}"
    show = f"{d.day} {MONTHS_EN[d.month - 1]}"
    if year:
        speak, show = f"{speak} {to_words(d.year, lang)}", f"{show} {d.year}"
    return Line(speak, show)


def month_line(day: date) -> Line:
    """A month as she hears it ("नवंबर दो हज़ार छब्बीस") and sees it ("Nov 2026")."""
    from ..core.language import current

    lang = current()
    return Line(f"{_words(lang)['dev_months'][day.month - 1]} {to_words(day.year, lang)}",
                f"{MONTHS_EN[day.month - 1]} {day.year}")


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
              fine: int | None = None, *, voluntary: int | None = None, lang: str = DEFAULT_LANGUAGE) -> Line:
    """`read_back`: 'सुनीता जी, बचत सौ रुपये, किस्त पाँच सौ रुपये, कुल छह सौ रुपये। सही है?'
    Numbers in words to hear and in digits to see. `voluntary` is the part of the savings above
    the compulsory amount, said after the amounts ("इसमें पचास रुपये स्वैच्छिक बचत है")."""
    check_language(lang)
    who = say("rb_name", name=name)
    amounts = heard_amounts(savings, repayment, fine)
    if voluntary:
        note = say("rb_voluntary_note", amount=voluntary)
        amounts = Line(f"{amounts.speak}। {note.speak}", f"{amounts.show}. {note.show}")
    question = say("rb_question")
    return Line(f"{who.speak}, {amounts.speak}। {question.speak}",
                f"{who.show}, {amounts.show}. {question.show}")


def read_back_request(name: Name, kind: str, amount: int, lang: str = DEFAULT_LANGUAGE) -> Line:
    """A drafted request read back before anything happens: 'सुनीता जी, लोन दस हज़ार रुपये। सही है?'"""
    check_language(lang)
    return say("rb_draft_request", name=name, what=say(f"rb_what_{kind}"), amount=amount)
