"""Tier 1 of the assistant: our own rules. Zero tokens, instant, works with no key.

Common questions ("सुनीता का कितना जमा है?", "आज कितना जमा हुआ?", "किसने अभी नहीं दिया?",
"अगली बैठक कब है?") never reach Gemini. Only questions these rules can't place go to the model.
"""

from __future__ import annotations

from typing import Any

from ..voice.parse.names import NameIndex
from ..voice.parse.normalize import tokenize, word_set
from ..voice.parse.numbers import find_numbers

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
_SUMMARY = word_set("सारांश|सार|निचोड़|summary|summarise|summarize|saransh|saar|recap|overview")
_WHAT_HAPPENED = word_set("चर्चा|बातें|हुआ|हुई|charcha|baatein|hua|hui|discussed|discuss|happened")
_GROUP = word_set("समूह|ग्रुप|samooh|samuh|group")
_PRONOUN = word_set("उसका|उसकी|उसके|इसका|इसकी|इनका|इनकी|मेरा|मेरी|uska|uski|iska|inka|mera|meri|her|my")

_GIVE = word_set("दो|दे|दीजिए|दीजिये|देना|दें|दिलाओ|दिला|do|de|dijiye|dena|dein|give|grant")
_LOAN_ONLY = word_set("लोन|कर्ज|कर्जा|उधार|loan|karz|karza|udhaar")
_WITHDRAW = word_set("निकालो|निकाल|निकालें|निकालना|निकालिए|वापस|लौटाओ|लौटा|लौटाइए|withdraw|nikalo|nikal|wapas|vapas|lautao|return")
_ADD = word_set("जोड़ो|जोड़|जोड़ें|जोड़िए|जोड़ दो|डालो|डाल|add|jodo|jod|daalo|dalo|deposit")
_FUND = word_set("खाते|खाता|फंड|कोष|fund|khata|khate|kosh")
_ALL = word_set("सबके|सबका|सबकी|समूह|ग्रुप|sabke|sabka|samooh|group")
_MONEY = word_set("पैसे|पैसा|रुपये|paise|paisa|money|kitne|कितने|कितना|kitna")
_VERBS_AFTER = word_set("दो|दे|do|de|दीजिए|dijiye|दें|dein")   # "लोन दो": दो means give here, not 2

Plan = tuple[str, dict[str, Any]]


def command_amount(question: str) -> int | None:
    """The one amount in a command, read by our own parser (never by a model).

    "अनिता को 200 का लोन दो" -> 200, "दो सौ का लोन दे दो" -> 200: a give-verb after the action
    word is dropped first, so "दो" there isn't read as 2.
    """
    tokens = tokenize(question)
    action_at = next((i for i, t in enumerate(tokens) if t in _LOAN_ONLY | _WITHDRAW | _ADD), len(tokens))
    kept = [t for i, t in enumerate(tokens) if not (i > action_at and t in _VERBS_AFTER)]
    if kept and kept[-1] in _VERBS_AFTER:
        kept = kept[:-1]
    spans, warnings = find_numbers(kept)
    values = {s.value for s in spans}
    if len(values) != 1 or warnings:
        return None
    return values.pop()


def _command(tokens: list[str]) -> str | None:
    loan_at = next((i for i, t in enumerate(tokens) if t in _LOAN_ONLY), None)
    if loan_at is not None and any(t in _GIVE for t in tokens[loan_at + 1:]):
        return "propose_loan"
    has = set(tokens)
    if has & _WITHDRAW and (has & _SAVINGS or has & _GIVE):
        return "propose_withdrawal"
    if has & _ADD and has & _SAVINGS:
        return "propose_deposit"
    return None


def route(question: str, index: NameIndex, has_context: bool) -> Plan | None:
    ordered = tokenize(question)
    tokens = set(ordered)
    if not tokens:
        return None
    has = lambda words: bool(tokens & words)  # noqa: E731

    # Commands that move money: proposed only, applied after "haan"
    command = _command(ordered)
    if command:
        mentions = index.mentions(question)
        if mentions or has_context:
            return command, {"member": mentions[0].member.name_roman if mentions else None}

    # The group fund
    if has(_FUND) or (has(_ALL) and has(_MONEY) and not index.mentions(question) and not has(_TODAY)):
        return "group_fund", {}

    # A summary, or "what happened / was discussed in the meeting"
    if has(_SUMMARY) or (has(_MEETING) and has(_WHAT_HAPPENED) and not has(_HOW_MUCH)):
        return "meeting_summary", {"question": question}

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
    if member and find_numbers(ordered)[0] and not (has(_HOW_MUCH) or has(_BOTH)):
        return None        # a name and an amount but not a "how much" question: let the model decide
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
