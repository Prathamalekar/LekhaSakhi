"""Recognising member names in speech, across scripts.

Speech arrives in Devanagari ("अनिता", "संगीतइता"), but members are often typed in English
("anita", "sangeeta"). Chrome also sometimes spells a name it doesn't know as letters
("एएलएचआईए" = A-L-H-I-A). This module brings every form to one comparable Roman key, then
matches exactly, by alias, or fuzzily. The same resolver serves payments, notes and the assistant.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable

from .normalize import squash_roman, tokenize, word_set, lexicon

# ---- Devanagari -> Roman (for matching only, not for display) ------------------------------

_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h",
}
_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au"}
_MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au"}
_VIRAMA = "्"


def devanagari_to_roman(word: str) -> str:
    out: list[str] = []
    chars = list(word)
    for i, ch in enumerate(chars):
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if ch in _CONS:
            out.append(_CONS[ch])
            if nxt not in _MATRAS and nxt != _VIRAMA and nxt:      # inherent "a", but not at the very end
                out.append("a")
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in ("ं", "ँ"):
            out.append("n")
        elif ch.isascii() and ch.isalnum():
            out.append(ch.lower())
    return "".join(out)


# ---- Roman -> Devanagari (for speaking a name typed only in English) ------------------------

_R_CONS = [("chh", "छ"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"), ("th", "थ"), ("dh", "ध"), ("ph", "फ"),
           ("bh", "भ"), ("sh", "श"), ("k", "क"), ("g", "ग"), ("j", "ज"), ("t", "त"), ("d", "द"), ("n", "न"),
           ("p", "प"), ("f", "फ"), ("b", "ब"), ("m", "म"), ("y", "य"), ("r", "र"), ("l", "ल"), ("v", "व"),
           ("w", "व"), ("s", "स"), ("h", "ह"), ("z", "ज़"), ("q", "क"), ("c", "क"), ("x", "क्स")]
_R_VOWELS = [("aa", "आ", "ा"), ("ee", "ई", "ी"), ("ii", "ई", "ी"), ("oo", "ऊ", "ू"), ("uu", "ऊ", "ू"),
             ("ai", "ऐ", "ै"), ("au", "औ", "ौ"), ("a", "अ", ""), ("i", "इ", "ि"), ("u", "उ", "ु"),
             ("e", "ए", "े"), ("o", "ओ", "ो")]


def _match(text: str, i: int, table):
    for entry in table:
        if text.startswith(entry[0], i):
            return entry
    return None


def roman_to_devanagari(name: str) -> str:
    """'sangeeta' -> 'संगीता', 'anita' -> 'अनिता', 'meena' -> 'मीना'. Good enough to be spoken and matched."""
    words = []
    for word in name.lower().split():
        out, i, prev_cons = [], 0, False
        while i < len(word):
            v = _match(word, i, _R_VOWELS)
            if v:
                at_end = i + len(v[0]) == len(word)
                if prev_cons:
                    out.append("ा" if (v[0] == "a" and at_end and len(word) > 2) else v[2])
                else:
                    out.append(v[1])
                i += len(v[0])
                prev_cons = False
                continue
            c = _match(word, i, _R_CONS)
            if not c:
                i += 1
                continue
            following = _match(word, i + len(c[0]), _R_CONS)
            if c[0] in ("n", "m") and prev_cons is False and following and following[0][0] in "kgcjtdpb" and i > 0:
                out.append("ं")                                  # sangeeta: n before g -> anusvara
            else:
                if prev_cons:
                    out.append(_VIRAMA)                          # a consonant cluster
                out.append(c[1])
                prev_cons = True
                i += len(c[0])
                continue
            i += len(c[0])
        words.append("".join(out))
    return " ".join(w for w in words if w)


# ---- Spelled-out letters: "एएलएचआईए" -> "alhia" ----------------------------------------------

_LETTERS = sorted([("डब्ल्यू", "w"), ("क्यू", "q"), ("एक्स", "x"), ("जेड", "z"), ("ज़ेड", "z"), ("वाई", "y"), ("आई", "i"),
                   ("एफ", "f"), ("एच", "h"), ("एल", "l"), ("एम", "m"), ("एन", "n"), ("आर", "r"), ("एस", "s"),
                   ("बी", "b"), ("सी", "c"), ("डी", "d"), ("जी", "g"), ("जे", "j"), ("के", "k"), ("पी", "p"),
                   ("टी", "t"), ("यू", "u"), ("वी", "v"), ("ए", "a"), ("ई", "e"), ("ओ", "o")],
                  key=lambda x: -len(x[0]))


def spelled_letters(token: str) -> str | None:
    """If the whole token is English letter-names in Devanagari, return the letters; else None."""
    i, out = 0, []
    while i < len(token):
        hit = next(((dev, lat) for dev, lat in _LETTERS if token.startswith(dev, i)), None)
        if not hit:
            return None
        out.append(hit[1])
        i += len(hit[0])
    return "".join(out) if len(out) >= 3 else None


# ---- Matching ---------------------------------------------------------------------------------

def name_key(text: str) -> str:
    """One comparable Roman key for any spelling of a name."""
    parts = []
    for tok in text.split():
        if any("ऀ" <= c <= "ॿ" for c in tok):
            tok = spelled_letters(tok) or devanagari_to_roman(tok)
        parts.append(squash_roman("".join(c for c in tok.lower() if c.isalnum())))
    return " ".join(p for p in parts if p)


@dataclass(frozen=True)
class Person:
    id: str
    name_roman: str
    name_devanagari: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class Mention:
    member: Person
    heard: str          # the words as recognised
    exact: bool         # matched an exact name/alias (not fuzzy)


EXACT = 1.0          # the confidence of an exact name or alias (a confidence is never above it)


class NameIndex:
    FUZZY = 0.8

    def __init__(self, people: Iterable[Person]) -> None:
        self.people = list(people)
        self._exact: dict[str, Person] = {}
        self._keys: list[tuple[str, Person]] = []
        for p in self.people:
            forms = [p.name_roman, p.name_devanagari, *p.aliases]
            for form in forms:
                for tok in (" ".join(tokenize(form)), form.lower().strip()):
                    if tok:
                        self._exact.setdefault(tok, p)
                key = name_key(form)
                if key:
                    self._keys.append((key, p))
        common = lexicon()
        self._skip = (word_set(common["fillers"]) | word_set(common["yes"]) | word_set(common["no"])
                      | word_set(common["honorific"]))

    def resolve(self, text: str | None) -> tuple[Person | None, bool]:
        """(person, exact). Tries exact names and aliases, then spelled letters and fuzzy keys."""
        if not text or not text.strip():
            return None, True
        scored = self.score(text)
        return scored.member, scored.member is not None and scored.confidence >= EXACT

    def score(self, text: str | None) -> "MemberMatch":
        """The best member for a name, with a confidence: 1.0 for an exact name or alias, else the
        fuzzy similarity. Below FUZZY, or with two members almost equally close, no member."""
        heard = (text or "").strip()
        if not heard:
            return MemberMatch(None, 0.0, heard)
        cleaned = " ".join(t for t in tokenize(heard) if t not in ("जी", "ji", "didi", "दीदी"))
        for form in (cleaned, heard.lower()):
            if form in self._exact:
                return MemberMatch(self._exact[form], 1.0, heard)
        key = name_key(cleaned or heard)
        if not key or len(key.replace(" ", "")) < 3:
            return MemberMatch(None, 0.0, heard)
        best: dict[str, tuple[float, Person]] = {}
        for k, p in self._keys:
            ratio = SequenceMatcher(None, key, k).ratio()
            if ratio > best.get(p.id, (-1.0, p))[0]:
                best[p.id] = (ratio, p)
        scored = sorted(best.values(), key=lambda x: -x[0])
        if not scored:
            return MemberMatch(None, 0.0, heard)
        top = scored[0]
        confidence = round(top[0], 3)
        if top[0] < self.FUZZY:
            return MemberMatch(None, confidence, heard)
        if len(scored) > 1 and scored[1][0] > top[0] - 0.05:
            # two members almost equally close: don't guess, ask which one
            return MemberMatch(None, confidence, heard, (top[1], scored[1][1]))
        return MemberMatch(top[1], confidence, heard)

    def mentions(self, text: str) -> list[Mention]:
        """Every member named in a sentence, in order, each once."""
        tokens = tokenize(text)
        found: list[Mention] = []
        seen: set[str] = set()
        i = 0
        while i < len(tokens):
            hit = None
            for width in (2, 1):
                chunk = " ".join(tokens[i:i + width])
                if width == 1 and (chunk in self._skip or chunk.isdigit() or len(chunk) < 3):
                    break
                person, exact = self.resolve(chunk)
                if person:
                    hit = (person, chunk, exact, width)
                    break
            if hit:
                if hit[0].id not in seen:
                    found.append(Mention(hit[0], hit[1], hit[2]))
                    seen.add(hit[0].id)
                i += hit[3]
            else:
                i += 1
        return found


@dataclass(frozen=True)
class MemberMatch:
    """`match_member`'s answer. No member means ask again; `candidates` are the two names it
    could not choose between ("सुनीता या सुनैना?")."""
    member: Person | None
    confidence: float
    heard: str
    candidates: tuple[Person, ...] = ()

    @property
    def ask_again(self) -> bool:
        return self.member is None


def match_member(text: str, directory: "NameIndex | Iterable[Person]") -> MemberMatch:
    """`match_member`: who was named. The whole text as a name first ("सुनीता जी"), then the one
    member named inside a sentence ("सुनीता जी सौ बचत"). Two members named, or none above the
    threshold: no member, so the app asks again."""
    index = directory if isinstance(directory, NameIndex) else NameIndex(directory)
    whole = index.score(text)
    if whole.member is not None or whole.candidates:
        return whole
    found = index.mentions(text or "")
    if len(found) == 1:
        named = index.score(found[0].heard)
        return MemberMatch(found[0].member, named.confidence, found[0].heard)
    if len(found) > 1:
        return MemberMatch(None, 0.0, (text or "").strip(), tuple(m.member for m in found[:2]))
    return whole


def person_from_row(member, variants: list[str] | tuple[str, ...] = ()) -> Person:
    """A Member table row -> Person, adding the Devanagari spelling of an English-only name.
    `variants` are her other spellings (registry.members.variants_by_member)."""
    aliases = tuple(variants)
    dev = member.name_devanagari
    if not dev or dev == member.name_roman:
        dev = roman_to_devanagari(member.name_roman) or member.name_roman
    return Person(member.id, member.name_roman, dev, aliases)
