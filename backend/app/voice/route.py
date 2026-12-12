"""`route_intent`: which screen her sentence asks for, so she can just say what she wants.

"Mujhe paanch hazaar ka loan chahiye" opens the loan request; "meri bachat kitni hai" opens her
khata. The model only picks a place from a fixed list. It never reads or writes an amount, a name
or attendance (rule 2): the screen it opens asks again, our own parser hears the numbers, and
nothing counts before her "haan".

The phone decides offline by itself (its own small model, then keyword rules); this is the online
answer, with Gemini when GEMINI_API_KEY is set. The sentence is sent to Gemini and nothing else:
no member, no balance, no group. It is not stored or logged.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Protocol

from .providers.base import ProviderError

MAX_TEXT = 300
log = logging.getLogger("lekhasakhi.voice")

# The places her own phone can open, with what each is for. The phone sends the ones she may use.
PLACES: dict[str, str] = {
    "khata": "her savings and what she owes (bachat, khata, jama, kitna paisa hai)",
    "loan": "her running loans: what is left, the next instalment, how late (mera loan, kisht kab hai)",
    "loan_request": "she wants a new loan or more money from the group (loan chahiye, karza lena hai)",
    "approvals": "proposals she must approve or sign (manzoori, sign karna, haan dena)",
    "scan": "scan the group phone's QR code to approve without internet",
    "privacy": "her consents and her data (sahmati, meri jaankari)",
    "call": "the app phones her and says her balance aloud (call karo, phone par batao)",
    "passbook": "her passbook as a PDF to keep or print (passbook, parchi)",
    "group": "the group's screens: start or run a meeting, members, books (meeting shuru, samooh)",
    "help": "she does not know how to use the app or asks for help (madad, samajh nahi aaya)",
}
UNKNOWN = "unknown"

SYSTEM = (
    "A woman in a self-help group in India speaks one sentence to her bookkeeping app (Hindi, Hinglish "
    "or English). Pick the one place in the app her sentence asks for, from the list given. Answer "
    "'unknown' if none fits or the sentence is unclear. Do not answer anything else: no amounts, no names."
)


class Extractor(Protocol):
    name: str

    def extract(self, system_instruction: str, contents: str, schema: dict[str, Any]) -> str: ...


def allowed_places(asked: list[str]) -> list[str]:
    """The places the phone offered, in PLACES' order; unknown names are dropped."""
    wanted = set(asked)
    return [p for p in PLACES if p in wanted]


def route_intent(text: str, places: list[str], *, extractor: Extractor | None) -> str | None:
    """Her sentence and the places she may use -> one of them, or None (no model, no answer, unclear)."""
    sentence = " ".join((text or "").split())
    allowed = allowed_places(places)
    if extractor is None or not sentence or len(sentence) > MAX_TEXT or not allowed:
        return None
    listing = "\n".join(f"- {p}: {PLACES[p]}" for p in allowed)
    schema = {"type": "object", "properties": {"place": {"type": "string", "enum": [*allowed, UNKNOWN]}},
              "required": ["place"]}
    try:
        raw = extractor.extract(SYSTEM, f"Places:\n{listing}\n\nHer sentence: {sentence}", schema)
        place = json.loads(raw).get("place")
    except ProviderError as exc:
        log.warning("route_intent: the model failed (%s)", exc.kind)
        return None
    except (ValueError, TypeError, AttributeError) as exc:
        log.warning("route_intent: answer refused (%s)", type(exc).__name__)
        return None
    return place if place in allowed else None
