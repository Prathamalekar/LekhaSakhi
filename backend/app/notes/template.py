"""Notes without Gemini: no key, or Gemini failed. Built from our own code only.

Every discussion line is kept unsummarised under "बातचीत", so nothing said is lost.
Two simple rule-based finds use the existing language code: the next meeting date
("अगली बैठक पाँच तारीख को …") and loan requests (a member name, an amount, "लोन चाहिए").
"""

from __future__ import annotations

from datetime import date

from ..voice.parse.normalize import tokenize, word_set
from ..voice.parse.numbers import find_numbers
from .checker import Checker, CheckResult
from .prompt import Line
from .schema import DiscussionLine, StoredLoanRequest, StoredNextMeeting

_NEXT = word_set("अगली|अगले|agli|agle|next")
_MEETING = word_set("बैठक|मीटिंग|baithak|meeting")
_DATE_WORD = word_set("तारीख|तारिख|तरीख|tarikh|tareekh|date")
_LOAN = word_set("लोन|loan|कर्ज|karz")
_ASK = word_set("चाहिए|चाहिये|चाहीए|चाहीई|चाहिई|चाहीये|माँग|मांग|chahiye|chaiye|chahie|maang|mang")


def next_meeting_date(text: str, meeting_date: date) -> date | None:
    """'अगली बैठक पाँच तारीख को' on 30 Nov -> 5 Dec (the next 5th after the meeting)."""
    tokens = tokenize(text)
    if not (set(tokens) & _NEXT and set(tokens) & _MEETING):
        return None
    spans, _ = find_numbers(tokens)
    for s in spans:
        if s.end + 1 < len(tokens) and tokens[s.end + 1] in _DATE_WORD and 1 <= s.value <= 31:
            year, month = meeting_date.year, meeting_date.month
            if s.value <= meeting_date.day:
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)
            try:
                return date(year, month, s.value)
            except ValueError:
                return None
    return None


def build_template(lines: list[Line], checker: Checker, meeting_date: date,
                   speakers: dict[str, int | None]) -> tuple[CheckResult, list[DiscussionLine]]:
    r = CheckResult(summary_en=f"Template notes (no AI draft). {len(lines)} discussion line(s) recorded.")
    discussion: list[DiscussionLine] = []
    for line in lines:
        discussion.append(DiscussionLine(id=f"t{len(discussion) + 1}", text_hi=line.text,
                                         member_name=line.speaker, source_ids=[line.uid]))
        tokens = tokenize(line.text)

        when = next_meeting_date(line.text, meeting_date)
        if when and r.next_meeting is None:
            r.next_meeting = StoredNextMeeting(date=when.isoformat(), place_hi=None, source_ids=[line.uid])

        if set(tokens) & _LOAN and set(tokens) & _ASK:
            mentions = checker.index.mentions(line.text)
            member = checker.member(mentions[0].member.name_roman)[0] if mentions else None
            if member is None and speakers.get(line.uid):
                member = checker._by_id.get(speakers[line.uid])
            spans, _ = find_numbers(tokens)
            amounts = [s.value for s in spans
                       if not (s.end + 1 < len(tokens) and tokens[s.end + 1] in _DATE_WORD) and s.value >= 100]
            purpose = ""
            words = line.text.split()
            for i, w in enumerate(words):
                if any(a in w for a in ("चाहिए", "चाहिये", "चाहीए", "चाहीई", "चाहिई", "चाहीये")):
                    purpose = " ".join(words[i + 1:])
                    break
            r.loan_requests.append(StoredLoanRequest(
                id=f"l{len(r.loan_requests) + 1}", member_name=member.name_roman if member else None,
                member_id=member.id if member else None, amount_requested=amounts[0] if amounts else None,
                purpose_hi=purpose, status="requested", source_ids=[line.uid]))
    return r, discussion
