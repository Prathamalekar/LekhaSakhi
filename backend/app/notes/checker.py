"""Checks Gemini's draft like any untrusted input (docs/NOTES_ARCHITECTURE.md, "Checking the draft").

Each item must be traceable to what was said, use real member names, and carry no money
facts. Anything doubtful moves to `uncertain` instead of being dropped silently, so the group
hears it during read-back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from ..voice.parse.amounts import field_of
from ..voice.parse.normalize import lexicon, tokenize, word_set
from ..voice.parse.names import NameIndex, Person
from ..voice.parse.numbers import find_numbers
from .prompt import MemberFact
from .schema import (MAX_ITEMS, NotesDraft, StoredActionItem, StoredDecision, StoredIssue,
                     StoredLoanRequest, StoredNextMeeting, StoredUncertain)

MAX_TEXT_HI = 200
MAX_SUMMARY_WORDS = 80
MAX_LOAN_REQUEST = 1_00_000
_MARKDOWN = re.compile(r"[*_#`>|~\[\]]")
_NOT_TEXT = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")  # emoji and pictographs
_GROUP_WORDS = {"group", "samooh", "समूह", "सब", "sab"}
# Words that make a sentence a money fact. "लोन" alone is not one: loan *requests* are allowed.
_EXTRA_MONEY_WORDS = "ब्याज|बाकी|बकाया|बैलेंस|byaaj|byaj|interest|balance|baaki|bakaya|repayment|repaid|deposit|deposited"


@dataclass
class CheckResult:
    decisions: list[StoredDecision] = field(default_factory=list)
    loan_requests: list[StoredLoanRequest] = field(default_factory=list)
    issues: list[StoredIssue] = field(default_factory=list)
    action_items: list[StoredActionItem] = field(default_factory=list)
    next_meeting: StoredNextMeeting | None = None
    summary_en: str = ""
    uncertain: list[StoredUncertain] = field(default_factory=list)
    log: list[str] = field(default_factory=list)   # every check that changed something


class Checker:
    def __init__(self, members: list[MemberFact], meeting_date: date, utterances: dict[str, str],
                 covered: dict[str, str] | None = None) -> None:
        self.meeting_date = meeting_date
        self.utterances = utterances            # u-id -> text that we actually sent
        self.covered = covered or {}            # a merged-away u-id -> the u-id of the line it was joined into
        self._by_id = {m.id: m for m in members}
        self.index = NameIndex(Person(m.id, m.name_roman, m.name_devanagari, tuple(m.aliases)) for m in members)
        self._money_words = word_set(_EXTRA_MONEY_WORDS)
        self._loan_words = word_set(lexicon()["fields"]["repayment"]) & word_set("लोन|loan")

    # ---- helpers ------------------------------------------------------------------------

    @staticmethod
    def _key(name: str) -> str:
        tokens = [t for t in tokenize(name) if t not in ("जी", "ji", "didi", "दीदी")]
        return " ".join(tokens)

    def member(self, name: str | None) -> tuple[MemberFact | None, bool]:
        """(member, recognised). Exact, alias, cross-script or fuzzy (names.py). None/empty is a valid 'unknown'."""
        if not name or not name.strip():
            return None, True
        person, _exact = self.index.resolve(name)
        found = self._by_id.get(person.id) if person else None
        return found, found is not None

    def sources(self, ids: list[str]) -> list[str]:
        seen: list[str] = []
        for i in ids:
            uid = str(i).strip().lower()
            uid = self.covered.get(uid, uid)
            if uid in self.utterances and uid not in seen:
                seen.append(uid)
        return seen

    def money_fact(self, text: str) -> bool:
        """True if the text states savings, repayment, interest, fines or a balance with a number."""
        tokens = tokenize(text)
        spans, _ = find_numbers(tokens)
        if not spans:
            return False
        for t in tokens:
            if t in self._money_words:
                return True
            if field_of(t) and t not in self._loan_words:
                return True
        return False

    @staticmethod
    def readable_hi(text: str | None) -> str | None:
        """Strip Markdown/emoji, cap at 200 characters. None if it isn't mostly Devanagari."""
        if not text:
            return None
        clean = " ".join(_NOT_TEXT.sub("", _MARKDOWN.sub("", text)).split())
        letters = [c for c in clean if c.isalpha() or "ऀ" <= c <= "ॿ"]
        if not letters:
            return None
        devanagari = sum(1 for c in letters if "ऀ" <= c <= "ॿ")
        if devanagari / len(letters) < 0.5:
            return None
        if len(clean) > MAX_TEXT_HI:
            clean = clean[:MAX_TEXT_HI].rsplit(" ", 1)[0] + "…"
        return clean

    def valid_date(self, value: str | None) -> tuple[str | None, bool]:
        if value is None or not str(value).strip():
            return None, True
        try:
            d = date.fromisoformat(str(value).strip())
        except ValueError:
            return None, False
        ok = self.meeting_date <= d <= self.meeting_date + timedelta(days=183)
        return (d.isoformat(), True) if ok else (None, False)

    def amount_said(self, amount: int, source_ids: list[str]) -> bool:
        for uid in source_ids:
            spans, _ = find_numbers(tokenize(self.utterances[uid]))
            if any(s.value == amount for s in spans):
                return True
        return False

    def summary(self, text: str) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", " ".join((text or "").split()))
        kept = [s for s in sentences if s and not self.money_fact(s)]
        out: list[str] = []
        words = 0
        for s in kept:
            n = len(s.split())
            if words + n > MAX_SUMMARY_WORDS:
                break
            out.append(s)
            words += n
        if not out and kept:   # one very long sentence: cut it at the word limit
            out = [" ".join(kept[0].split()[:MAX_SUMMARY_WORDS])]
        return " ".join(out)

    # ---- the check ------------------------------------------------------------------------

    def check(self, draft: NotesDraft) -> CheckResult:
        r = CheckResult()
        doubt: list[tuple[str, str, list[str]]] = []   # (text_hi, reason, sources)

        def keep_sources(kind: str, ids: list[str]) -> list[str] | None:
            good = self.sources(ids)
            if len(good) < len(ids):
                r.log.append(f"{kind}: removed unknown source ids {sorted(set(ids) - set(good))}")
            if not good:
                r.log.append(f"{kind}: dropped, no valid source ids")
                return None
            return good

        for d in draft.decisions[:MAX_ITEMS]:
            src = keep_sources("decision", d.source_ids)
            if src is None:
                continue
            if self.money_fact(d.text_hi) or self.money_fact(d.text_en):
                r.log.append("decision: removed, states a payment (money comes only from the ledger)")
                continue
            text = self.readable_hi(d.text_hi)
            if text is None:
                doubt.append((d.text_hi, "text not readable Hindi", src))
                continue
            r.decisions.append(StoredDecision(id=f"d{len(r.decisions) + 1}", text_hi=text,
                                              text_en=d.text_en.strip(), source_ids=src))

        for lr in draft.loan_requests[:MAX_ITEMS]:
            src = keep_sources("loan request", lr.source_ids)
            if src is None:
                continue
            purpose = self.readable_hi(lr.purpose_hi) or ""
            if self.money_fact(purpose):
                r.log.append("loan request: removed, purpose states a payment")
                continue
            member, known = self.member(lr.member_name)
            if not known:
                doubt.append((f"{lr.member_name}: {purpose}", "name not recognised", src))
            amount = lr.amount_requested
            if amount is not None and not (1 <= amount <= MAX_LOAN_REQUEST and self.amount_said(amount, src)):
                doubt.append((f"{lr.member_name or ''} {purpose}".strip(), "amount not found in what was said", src))
                r.log.append(f"loan request: amount {amount} moved to uncertain")
                continue
            r.loan_requests.append(StoredLoanRequest(
                id=f"l{len(r.loan_requests) + 1}", member_name=member.name_roman if member else None,
                member_id=member.id if member else None, amount_requested=amount, purpose_hi=purpose,
                status=lr.status, source_ids=src))

        for issue in draft.issues[:MAX_ITEMS]:
            src = keep_sources("issue", issue.source_ids)
            if src is None:
                continue
            if self.money_fact(issue.text_hi):
                r.log.append("issue: removed, states a payment")
                continue
            text = self.readable_hi(issue.text_hi)
            if text is None:
                doubt.append((issue.text_hi, "text not readable Hindi", src))
                continue
            member, known = self.member(issue.raised_by)
            if not known:
                doubt.append((text, "name not recognised", src))
            r.issues.append(StoredIssue(id=f"i{len(r.issues) + 1}", text_hi=text,
                                        raised_by=member.name_roman if member else None,
                                        raised_by_id=member.id if member else None, source_ids=src))

        for a in draft.action_items[:MAX_ITEMS]:
            src = keep_sources("action item", a.source_ids)
            if src is None:
                continue
            if self.money_fact(a.what_hi):
                r.log.append("action item: removed, states a payment")
                continue
            text = self.readable_hi(a.what_hi)
            if text is None:
                doubt.append((a.what_hi, "text not readable Hindi", src))
                continue
            due, ok = self.valid_date(a.due_date)
            if not ok:
                doubt.append((text, "date not valid", src))
                r.log.append(f"action item: date {a.due_date} moved to uncertain")
                continue
            who_name, who_id = None, None
            if a.who and self._key(a.who) in _GROUP_WORDS:
                who_name = "group"
            else:
                member, known = self.member(a.who)
                if not known:
                    doubt.append((text, "name not recognised", src))
                who_name, who_id = (member.name_roman, member.id) if member else (None, None)
            r.action_items.append(StoredActionItem(id=f"a{len(r.action_items) + 1}", who=who_name, who_id=who_id,
                                                   what_hi=text, due_date=due, source_ids=src))

        nm = draft.next_meeting
        if nm and (nm.date or nm.place_hi):
            src = self.sources(nm.source_ids)
            if not src:
                r.log.append("next meeting: dropped, no valid source ids")
            else:
                when, ok = self.valid_date(nm.date)
                place = self.readable_hi(nm.place_hi)
                if not ok:
                    doubt.append((place or "अगली बैठक", "date not valid", src))
                if when or place:
                    r.next_meeting = StoredNextMeeting(date=when, place_hi=place, source_ids=src)

        for u in draft.uncertain[:MAX_ITEMS]:
            src = self.sources(u.source_ids)
            if src and not self.money_fact(u.text_hi):
                doubt.append((u.text_hi, u.reason, src))

        for text, reason, src in doubt[:MAX_ITEMS]:
            shown = self.readable_hi(text) or text[:MAX_TEXT_HI]
            r.uncertain.append(StoredUncertain(id=f"q{len(r.uncertain) + 1}", text_hi=shown,
                                               reason=reason, source_ids=src))
        r.summary_en = self.summary(draft.summary_en)
        if r.summary_en != " ".join((draft.summary_en or "").split()):
            r.log.append("summary: trimmed (money facts or length)")
        return r
