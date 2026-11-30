"""Tier 1 of the assistant: our own rules. Zero tokens, instant, works with no key.

Common questions ("सुनीता का कितना जमा है?", "आज कितना जमा हुआ?", "किसने अभी नहीं दिया?",
"अगली बैठक कब है?") never reach Gemini. Only questions these rules can't place go to the model.
"""

from __future__ import annotations

from typing import Any

from ..language.names import NameIndex
from ..language.normalize import tokenize, word_set

_SAVINGS = word_set("जमा|बचत|सेविंग|सेविंग्स|jama|bachat|saving|savings")
_LOAN = word_set("लोन|बाकी|बकाया|उधार|कर्ज|कर्जा|loan|baaki|baki|bakaya|udhaar|karz")
_BOTH = word_set("हिसाब|बैलेंस|balance|hisaab|hisab|khata|खाता")
_TODAY = word_set("आज|aaj|today|अभी|abhi|इस|is")
_HOW_MUCH = word_set("कितना|कितने|कितनी|कुल|टोटल|kitna|kitne|kitni|kul|total|how")
_COLLECTED = word_set("जमा|हुआ|आया|आए|collection|collected|hua|aaya|jama")
_PAID = word_set("दिया|दिए|दी|किया|किए|जमा|भरा|diya|diye|kiya|bhara|paid")
_WHO = word_set("किसने|किसका|किसकी|कौन|kisne|kiska|kiski|kaun|who")
_NOT = word_set("नहीं|नही|बाकी|बचा|बची|nahi|nahin|baaki|baki|bacha|remaining|not")
_NEXT = word_set("अगली|अगले|agli|agle|next")
_MEETING = word_set("बैठक|मीटिंग|baithak|meeting")
_DECISION = word_set("फैसला|फैसले|निर्णय|तय|faisla|faisle|decision|decisions|decided")
_REQUEST = word_set("माँग|मांग|माँगा|मांगा|चाहिए|maang|mang|request|requests")
_ISSUE = word_set("समस्या|समस्याएं|समस्याएँ|दिक्कत|परेशानी|samasya|dikkat|problem|problems|issue|issues")
_ACTION = word_set("काम|जिम्मेदारी|kaam|task|tasks|action")
_NOTES = word_set("नोट्स|नोट|notes|minutes|बातचीत|baatcheet")
_GROUP = word_set("समूह|ग्रुप|samooh|samuh|group")
_PRONOUN = word_set("उसका|उसकी|उसके|इसका|इसकी|इनका|इनकी|मेरा|मेरी|uska|uski|iska|inka|mera|meri|her|my")

Plan = tuple[str, dict[str, Any]]


def route(question: str, index: NameIndex, has_context: bool) -> Plan | None:
    tokens = set(tokenize(question))
    if not tokens:
        return None
    has = lambda words: bool(tokens & words)  # noqa: E731

    # Meeting notes
    if has(_NEXT) and has(_MEETING):
        return "meeting_notes", {"section": "next_meeting"}
    if has(_DECISION):
        return "meeting_notes", {"section": "decisions"}
    if has(_ISSUE):
        return "meeting_notes", {"section": "issues"}
    if has(_LOAN) and has(_REQUEST) and not index.mentions(question):
        return "meeting_notes", {"section": "loan_requests"}
    if has(_ACTION) and (has(_NOTES) or has(_WHO)):
        return "meeting_notes", {"section": "action_items"}
    if has(_NOTES):
        return "meeting_notes", {"section": "all"}

    # Who hasn't paid
    if has(_WHO) and has(_NOT):
        return "who_has_not_paid", {}

    # One member: by name, or "her/my" meaning the member from the last answer
    mentions = index.mentions(question)
    member = mentions[0].member.name_roman if mentions else None
    if member or (has_context and has(_PRONOUN)):
        if has(_TODAY) and has(_PAID) and not has(_HOW_MUCH & _BOTH):
            return "member_paid_today", {"member": member}
        if has(_BOTH) or (has(_SAVINGS) and has(_LOAN)):
            kind = "both"
        elif has(_LOAN):
            kind = "loan"
        elif has(_SAVINGS):
            kind = "savings"
        else:
            kind = "both"
        return "member_balance", {"member": member, "kind": kind}

    # The whole group, or this meeting
    if has(_GROUP) and (has(_HOW_MUCH) or has(_BOTH)):
        return "group_overview", {}
    if (has(_TODAY) and (has(_HOW_MUCH) or has(_COLLECTED))) or (has(_HOW_MUCH) and has(_COLLECTED)):
        return "meeting_totals", {}
    return None
