"""`classify_intent`: what she wants, from her words and what the app was waiting for.

Rules only, no model: each intent's words live in the language's lexicon ("intents"). The answer
is one of INTENTS, or None when the words don't decide it (the app then asks again or offers
help). The checks run from the most specific to the most general:

    waiting for a "haan"?   "नहीं, किस्त गलत है" -> correction, "हाँ जी" -> yes, "नहीं" -> no
    a complaint or help     "मेरे साथ धोखा हुआ" -> complaint, "समझ नहीं आया" -> help
    a request               "दस हज़ार का लोन चाहिए" -> loan, "बचत से पाँच सौ निकालना है" -> withdrawal,
                            "बेटी की पढ़ाई के लिए बीस हज़ार जोड़ना है" -> goal
    a question              "मेरा लोन कितना बाकी है?" -> question (a loan word alone is not a request)
    money in her turn       "सौ बचत, पाँच सौ किस्त" -> payment
    a plain answer          "हाँ" -> yes, "गलत है" -> correction
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from .amounts import field_of
from .intents import NO, YES, which_field, yes_no
from .normalize import DEFAULT_LANGUAGE, check_language, lexicon, normalize_text
from .numbers import find_numbers

PAYMENT, CORRECTION, QUESTION, LOAN, WITHDRAWAL, GOAL, COMPLAINT, HELP = (
    "payment", "correction", "question", "loan", "withdrawal", "goal", "complaint", "help")
INTENTS = (PAYMENT, YES, NO, CORRECTION, QUESTION, LOAN, WITHDRAWAL, GOAL, COMPLAINT, HELP)
CONFIRM, TURN = "confirm", "turn"         # what the app was waiting for


@dataclass(frozen=True)
class IntentContext:
    """What the app was waiting for: CONFIRM after a read-back, TURN when it asked for her money,
    None for an open question ("बोलिए, क्या करना है?")."""
    waiting_for: str | None = None


@lru_cache(maxsize=1)
def _phrases() -> dict[str, tuple[tuple[str, ...], ...]]:
    """Each intent's entries as token tuples, so "समझ नहीं" matches as two words in a row."""
    return {name: tuple(tuple(normalize_text(w).split()) for w in entry.split("|") if w.strip())
            for name, entry in lexicon()["intents"].items()}


def _has(tokens: list[str], name: str) -> bool:
    for words in _phrases()[name]:
        n = len(words)
        if n and any(tuple(tokens[i:i + n]) == words for i in range(len(tokens) - n + 1)):
            return True
    return False


def classify_intent(text: str, context: IntentContext | None = None,
                    lang: str = DEFAULT_LANGUAGE) -> str | None:
    """Text and context -> one of INTENTS, or None when the words don't decide it."""
    check_language(lang)
    tokens = normalize_text(text).split()
    if not tokens:
        return None
    waiting = (context or IntentContext()).waiting_for
    answer = yes_no(text)

    if waiting == CONFIRM:
        if _has(tokens, CORRECTION) or (answer == NO and which_field(text)):
            return CORRECTION
        if answer:
            return answer
    if _has(tokens, COMPLAINT):
        return COMPLAINT
    if _has(tokens, HELP):
        return HELP
    if _has(tokens, WITHDRAWAL):
        return WITHDRAWAL
    if _has(tokens, LOAN) and _has(tokens, "request"):
        return LOAN
    if _has(tokens, GOAL):
        return GOAL
    if _has(tokens, QUESTION) or text.rstrip().endswith("?"):
        return QUESTION
    spans, _ = find_numbers(tokens)
    if spans and (waiting == TURN or any(field_of(t) for t in tokens)):
        return PAYMENT
    if _has(tokens, CORRECTION):
        return CORRECTION
    return answer
