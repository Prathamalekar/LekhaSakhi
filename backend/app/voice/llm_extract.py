"""`llm_extract`: understand a messy sentence when the rules could not. Only a draft.

Four locks keep the model away from money:

1. It runs only after the rule-based parser has failed, and only when LLM_PROVIDER=gemini.
2. It sees the sentence and the field names, nothing else: no balance, no dues, no member list.
3. It may only *label* numbers our own parser found in the sentence. An amount the sentence
   doesn't contain, a fraction, a float or anything above the limit throws the whole draft away.
4. The draft is read back like any other turn, and nothing is saved until she says "haan".
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Protocol

from .parse.amounts import FIELDS, MAX_AMOUNT
from .parse.classify import IntentContext
from .parse.names import MemberMatch, Person, match_member
from .parse.normalize import DEFAULT_LANGUAGE, check_language, tokenize
from .parse.numbers import find_numbers
from .providers.base import ProviderError

PAYMENT, REQUEST = "payment", "request"
REQUEST_KINDS = ("loan", "withdrawal")
MAX_TEXT = 500
MAX_PURPOSE = 200
MAX_MONTHS = 60
log = logging.getLogger("lekhasakhi.voice")


def _int_or_null() -> dict[str, Any]:
    """A fresh schema each time, so no two fields share (and could change) one dict."""
    return {"type": ["integer", "null"]}


SCHEMAS: dict[str, dict[str, Any]] = {
    PAYMENT: {
        "type": "object",
        "properties": {"member_name": {"type": ["string", "null"]}, **{name: _int_or_null() for name in FIELDS}},
        "required": ["member_name", *FIELDS],
    },
    REQUEST: {
        "type": "object",
        "properties": {"member_name": {"type": ["string", "null"]}, "kind": {"type": "string", "enum": list(REQUEST_KINDS)},
                       "amount": _int_or_null(), "months": _int_or_null(), "purpose": {"type": ["string", "null"]}},
        "required": ["member_name", "kind", "amount", "months", "purpose"],
    },
}

SYSTEM = (
    "You read one sentence spoken in a women's self-help group meeting in India (Hindi, Hinglish or "
    "English). Fill the JSON schema from that sentence only. Amounts are whole rupees and must be numbers "
    "the speaker actually said; never calculate, add or guess an amount. Field meanings: savings = "
    "compulsory savings (bachat, jama); voluntary = extra savings above it; repayment = loan instalment "
    "(kisht); fine = penalty (jurmana); other = any other fee or receipt; kind = loan (she asks for a "
    "loan) or withdrawal (she wants her savings back); months = the loan period if said; purpose = why, in "
    "a few words. member_name = the name she said, as heard, or null. Use null for anything not said."
)


class Extractor(Protocol):
    name: str

    def extract(self, system_instruction: str, contents: str, schema: dict[str, Any]) -> str: ...


@dataclass(frozen=True)
class Draft:
    """A draft proposal: read it back, then wait for "haan". Never posted as is."""
    schema: str
    amounts: dict[str, int] = field(default_factory=dict)      # payment: field -> rupees
    kind: str | None = None                                    # request: loan | withdrawal
    amount: int | None = None                                  # request: rupees
    months: int | None = None
    purpose: str = ""
    member: MemberMatch | None = None
    needs_read_back: bool = True


def _whole(value: Any, allowed: Counter, top: int) -> int | None:
    """A model value we accept: None, or a whole number our parser heard in the sentence."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= top or value not in allowed:
        raise ValueError("not a heard whole number")
    return value


def _each_once(used: list[int], heard: Counter) -> None:
    """Every number the model used was said, and each one is used only as often as it was said."""
    if Counter(used) - heard:
        raise ValueError("a number used more often than it was said")


def _validate(schema: str, data: Any, heard: Counter, directory: list[Person]) -> Draft:
    if not isinstance(data, dict):
        raise ValueError("not an object")
    name = data.get("member_name")
    member = match_member(name, directory) if isinstance(name, str) and name.strip() and directory else None
    if schema == PAYMENT:
        amounts = {f: v for f in FIELDS if (v := _whole(data.get(f), heard, MAX_AMOUNT)) is not None}
        if not amounts:
            raise ValueError("no amount")
        _each_once(list(amounts.values()), heard)
        return Draft(PAYMENT, amounts=amounts, member=member)
    kind = data.get("kind")
    if kind not in REQUEST_KINDS:
        raise ValueError("unknown request kind")
    amount = _whole(data.get("amount"), heard, 10 * MAX_AMOUNT)
    if amount is None:
        raise ValueError("no amount")
    months = _whole(data.get("months"), heard, MAX_MONTHS)
    _each_once([v for v in (amount, months) if v is not None], heard)
    purpose = data.get("purpose") or ""
    if not isinstance(purpose, str):
        raise ValueError("purpose is not text")
    return Draft(REQUEST, kind=kind, amount=amount, months=months, purpose=" ".join(purpose.split())[:MAX_PURPOSE],
                 member=member)


def llm_extract(text: str, schema: str = PAYMENT, context: IntentContext | None = None, *,
                extractor: Extractor | None, directory: Iterable[Person] = (),
                lang: str = DEFAULT_LANGUAGE) -> Draft | None:
    """Text, schema and context -> a draft, or None (no model, model failed, or the draft broke a rule).

    `context` says only what the app was waiting for; it is not sent to the model. The model gets
    the sentence and the schema, nothing else.
    """
    check_language(lang)
    if schema not in SCHEMAS:
        raise ValueError(f"unknown schema {schema!r}")
    sentence = " ".join((text or "").split())
    if extractor is None or not sentence or len(sentence) > MAX_TEXT:
        return None
    spans, _ = find_numbers(tokenize(sentence))
    heard = Counter(s.value for s in spans)
    if not heard:
        return None                       # nothing to label: the model may not supply a number
    try:
        raw = extractor.extract(SYSTEM, sentence, SCHEMAS[schema])
        return _validate(schema, json.loads(raw), heard, list(directory))
    except ProviderError as exc:
        log.warning("llm_extract: the model failed (%s)", exc.kind)
    except (ValueError, TypeError) as exc:    # json.JSONDecodeError is a ValueError
        log.warning("llm_extract: draft refused (%s)", type(exc).__name__)
    return None
