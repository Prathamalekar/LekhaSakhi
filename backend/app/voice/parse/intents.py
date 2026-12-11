"""Short answers: yes or no, which amount is wrong, a balance question, one amount.

Each parser runs only when the app is waiting for that kind of answer
(step 2 of understanding), so "haan" is never read as an amount and
"पाँच सौ" is never read as a yes.
"""

from __future__ import annotations

from functools import lru_cache

from .amounts import MAX_AMOUNT, field_of
from .normalize import DEFAULT_LANGUAGE, lexicon, tokenize, word_set
from .numbers import find_numbers

YES, NO = "yes", "no"
MAX_CASH = 10_00_000  # the cash count is a whole meeting's money, so allow more than one payment


UNSURE = "पता|pata"   # "पता नहीं": "I don't know", not "no"


@lru_cache(maxsize=32)
def _words(key: str, lang: str = DEFAULT_LANGUAGE) -> frozenset[str]:
    """Hindi's words, and her language's too when she speaks another ("हो", "नाही"): she may answer in either."""
    words = word_set(lexicon().get(key, UNSURE if key == "unsure" else ""))
    if lang != DEFAULT_LANGUAGE:
        words |= word_set(lexicon(lang).get(key, ""))
    return words


def yes_no(text: str, lang: str | None = None) -> str | None:
    """'haan', 'हाँ जी', 'theek hai' -> yes. 'nahi', 'जी नहीं', 'सही नहीं है' -> no. Both or neither -> None.
    In Marathi (her language, core.language, unless `lang` says) also 'हो', 'होय' -> yes; 'नाही', 'नको',
    'बरोबर नाही' -> no."""
    from ...core.language import current

    lang = lang or current()
    tokens = tokenize(text)
    yes_words, no_words = _words("yes", lang), _words("no", lang)
    # "पता नहीं" / "माहीत नाही" means "I don't know", not "no": ask again.
    unsure = _words("unsure", lang)
    if any(t in unsure and i + 1 < len(tokens) and tokens[i + 1] in no_words for i, t in enumerate(tokens)):
        return None
    honorific = _words("honorific")
    if len(tokens) > 1:
        tokens = [t for t in tokens if t not in honorific] or tokens[:1]  # जी counts only on its own
    yes = [i for i, t in enumerate(tokens) if t in yes_words]
    no = [i for i, t in enumerate(tokens) if t in no_words]
    if yes and no:
        # "सही नहीं" / "ठीक नहीं" / "बरोबर नाही" = "not right". "हाँ नहीं" stays ambiguous: ask again.
        negatable = _words("negatable", lang)
        if any(n == y + 1 and tokens[y] in negatable for y in yes for n in no):
            return NO
        return None
    if yes:
        return YES
    if no:
        return NO
    return None


def which_field(text: str) -> str | None:
    """'kisht' -> repayment, 'बचत' -> savings, 'जुर्माना' -> fine. Two different fields -> None."""
    fields = {f for t in tokenize(text) if (f := field_of(t))}
    return fields.pop() if len(fields) == 1 else None


def balance_question(text: str) -> str | None:
    """'मेरा कितना जमा है?' -> savings. 'मेरा बाकी बताओ' -> loan."""
    tokens = set(tokenize(text))
    loan = bool(tokens & _words("balance_loan"))
    savings = bool(tokens & _words("balance_savings"))
    if loan and not savings:
        return "loan"
    if savings and not loan:
        return "savings"
    return None


def one_amount(text: str, maximum: int = MAX_AMOUNT) -> int | None:
    """A single spoken amount: the corrected value, or the treasurer's cash count."""
    spans, warnings = find_numbers(tokenize(text))
    if len(spans) != 1 or warnings or spans[0].value > maximum:
        return None
    return spans[0].value


def cash_count(text: str) -> int | None:
    return one_amount(text, maximum=MAX_CASH)


def notes_action(text: str) -> str | None:
    """Notes read-back: 'हटा दो' -> remove, 'सही करो' / 'बदलो' -> correct. Both or neither -> None."""
    tokens = set(tokenize(text))
    remove = bool(tokens & _words("notes_remove"))
    correct = bool(tokens & _words("notes_correct"))
    if remove and not correct:
        return "remove"
    if correct and not remove:
        return "correct"
    return None
