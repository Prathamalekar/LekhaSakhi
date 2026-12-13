"""What the phone needs to understand and read back with no network, written by the server's own code.

    python -m app.voice.phone_fixtures      # writes the four files below, for each parser language

- frontend/src/voice/lang/<lang>/lexicon.json: the lexicon, as it is (the app bundles it)
- frontend/src/voice/lang/<lang>/phrases.json: the phrases the parser and the read-back use
- backend/tests/fixtures/voice/<lang>/readback.json: read-back cases and the server's lines
- backend/tests/fixtures/voice/<lang>/parse.json: what the server's parser makes of each sentence
  in the corpus, the recorded utterances and the edge cases below

tests/voice/test_phone_fixtures.py fails when a file is out of date, and the app's
src/voice/parity.test.ts fails when its port gives any other answer (docs/ANDROID_APP.md, A3).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from ..core.phrases import phrases_file
from ..ledger.engine import Balance, GroupRules
from ..meetings.agenda import Dues, dues_line
from ..meetings.group_transactions import read_back_line as group_money_line
from .parse.amounts import Alternative, parse_amounts, parse_best
from .parse.classify import CONFIRM, TURN, IntentContext, classify_intent
from .parse.intents import balance_question, cash_count, notes_action, one_amount, which_field, yes_no
from .parse.names import NameIndex, Person, devanagari_to_roman, match_member, name_key, roman_to_devanagari
from .parse.normalize import LANG_DIR, PARSER_LANGUAGES, tokenize
from .parse.numbers import find_numbers, parse_number
from .readback import _to_words, date_line, format_rupees, heard_amounts, read_back, read_back_request, to_words

BACKEND = Path(__file__).resolve().parents[2]
FRONTEND_LANG = BACKEND.parent / "frontend" / "src" / "voice" / "lang"
FIXTURES = BACKEND / "tests" / "fixtures"
SEED = BACKEND / "seed" / "jai_maa_durga_shg.json"

# The phrases the phone's parser, read-back and offline turn speak; the rest come with the phrases cache (A2).
PHONE_PHRASE_PREFIXES = ("rb_", "vm_", "explain_", "dues_", "cash_", "proposal_", "me_", "consent_",   # proposal_: the offline QR asks; me_, consent_: her own screens
                         "group_tx_", "agenda_", "route_", "sakhi_",                          # group money and the agenda, read offline; route_, sakhi_: Sakhi
                         "help_", "lesson_", "whats_new_")                                    # help, lessons and the update note, offline
PHONE_PHRASES = ("too_noisy", "one_at_a_time", "unusual", "maybe_heard", "voice_member_heard", "voice_which_member",
                 "voice_who_again", "say_correct_amount", "which_wrong", "notes_remove_or_correct", "saved",
                 "turn_paid_by", "turn_said_no", "turn_say_again", "meeting_proposals_waiting", "close_meeting")

# Sentences beyond the corpus: the corners of each rule, so the port cannot pass by luck.
EDGES = [
    "", "   ", "।", "₹", "₹1,50,000", "1,500 रुपये", "150.00किस्त", "150.50", "१५० बचत", "२,५०० किस्त",
    "₹150किस्त", "पाँच सौ सौ", "सौ सौ", "साढ़े तीन", "साढ़े तीन सौ", "सवा", "सवा सौ", "सवा हज़ार", "पौने दो सौ",
    "पौने सौ", "डेढ़", "डेढ़ हज़ार", "डेढ़ पाँच", "ढाई लाख", "साढ़े सात हज़ार", "सवा तीन", "one hundred and fifty",
    "and fifty", "twenty five", "five twenty", "twenty twenty", "fifty and", "पाँच सात", "दो हज़ार पाँच सौ पचास",
    "एक लाख पच्चीस हज़ार", "लाख", "हज़ार", "सौ हज़ार", "पाँच हज़ार सौ", "60000 बचत", "50000 बचत", "50001 किस्त",
    "1500000", "99,99,999", "सौ बचत, दो सौ बचत", "सौ बचत, सौ बचत", "सौ बचत, पचास एक्स्ट्रा बचत",
    "एक्स्ट्रा बचत पचास", "सौ बचत, बीस रुपये पासबुक फीस", "बीस रुपये पासबुक फीस", "सौ किस्त, दो सौ किस्त",
    "सौ बचत पचास", "सौ पचास", "बचत", "बचत किस्त सौ", "सौ बचत और किस्त", "₹150 किश्त है और बजट ₹250",
    "बचत सौ किस्त डेढ़ सौ जुर्माना बीस", "सौ बचत, साढ़े तीन किस्त", "chhah sau bachat", "hajaar kisht",
    "satrah", "ज़ुर्माना पचास", "jurmana pachaas", "budget sau", "sau rupaye jama", "हाँ नहीं", "सही नहीं",
    "सही नहीं है", "ठीक नहीं", "पता नहीं", "pata nahi", "जी", "जी हाँ", "जी नहीं", "हाँ जी", "haan ji", "nahi ji",
    "ok", "theek hai", "हटा दो", "सही करो", "हटा के सही करो", "बदलो", "मेरा कितना जमा है?", "मेरा बाकी बताओ",
    "मेरा जमा और बाकी", "loan kitna baaki hai", "सुनीता और मीना", "सुनीता", "सुनीता जी", "sunita didi",
    "एएलएचआईए", "एसयूएन", "sangeeta", "कमल", "kamala ji", "सुनीता जी सौ बचत", "मीना सौ बचत, सुनीता पचास",
    "गीता", "गिता", "geeta", "सीता", "रेखा मीना", "किरन", "पुश्पा", "दस हज़ार का लोन चाहिए", "लोन", "लोन चाहिए",
    "बचत से पाँच सौ निकालना है", "मेरे साथ धोखा हुआ", "समझ नहीं आया", "किस्त गलत है", "नहीं, किस्त गलत है",
    "नहीं बचत", "250?", "कितना?", "क्या", "सौ", "साठ", "तीन सौ तीस", "x y z", "abc", "क़िस्त", "छः सौ",
    "हाँ‍", "पाँच​ सौ", "ﾊﾝ", "٣٠٠", "Ⅻ", "İ",
]


def _seed_people() -> list[Person]:
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    return [Person(m["name_roman"], m["name_roman"], m["name_devanagari"], tuple(m.get("aliases", ())))
            for m in seed["members"]]


def _aliases(people: list[Person]) -> list[list[str]]:
    return [[p.name_devanagari, p.name_roman, *p.aliases] for p in people]


def _amounts(r) -> dict:
    out = {"kind": r.kind, "total": r.total, "warnings": list(r.warnings), "transcript": r.transcript}
    out.update({f: getattr(r, f) for f in ("savings", "repayment", "fine", "voluntary", "other")})
    return out


def _texts(lang: str) -> list[str]:
    corpus = json.loads((FIXTURES / "voice" / lang / "corpus.json").read_text(encoding="utf-8"))
    texts = [item[0] for key, items in corpus.items() if not key.startswith("_") for item in items]
    if lang == "hi":
        for u in json.loads((FIXTURES / "utterances.json").read_text(encoding="utf-8")):
            texts += [u.get("said") or ""] + [a["text"] for a in u["alternatives"]]
        texts += EDGES
    seen: set[str] = set()
    return [t for t in texts if not (t in seen or seen.add(t))]


def _parse_cases(lang: str) -> dict:
    people = _seed_people()
    index = NameIndex(people)
    aliases = _aliases(people)
    cases = []
    for text in _texts(lang):
        spans, warnings = find_numbers(tokenize(text))
        member = match_member(text, index)
        cases.append({
            "text": text,
            "tokens": tokenize(text),
            "numbers": {"spans": [[s.value, s.start, s.end] for s in spans], "warnings": warnings},
            "number": parse_number(text),
            "amounts": _amounts(parse_amounts(text, aliases)),
            "yes_no": yes_no(text), "field": which_field(text), "balance": balance_question(text),
            "one_amount": one_amount(text), "cash_count": cash_count(text), "notes_action": notes_action(text),
            "intent": {"none": classify_intent(text), "confirm": classify_intent(text, IntentContext(CONFIRM)),
                       "turn": classify_intent(text, IntentContext(TURN))},
            "member": {"name": member.member.id if member.member else None, "confidence": member.confidence,
                       "candidates": [p.id for p in member.candidates], "heard": member.heard},
            "name_key": name_key(text),
        })

    # Several guesses from the recogniser, as the phone gets them.
    alternatives: list[list[list]] = []
    if lang == "hi":
        for u in json.loads((FIXTURES / "utterances.json").read_text(encoding="utf-8")):
            alternatives.append([[a["text"], a.get("confidence", 0)] for a in u["alternatives"]])
    alternatives += [[], [["सौ", 0.9], ["साठ", 0.8]], [["सौ बचत", 0.5]], [["सौ बचत", 0]], [["सौ बचत", 0.69]],
                     [["सौ बचत", 0.7]], [["गड़बड़", 0.9], ["सौ बचत", 0.8], ["साठ बचत", 0.7]],
                     [["पाँच सौ", 0.5], ["पांच सौ", 0.4]], [["सुनीता और मीना सौ", 0.9]], [["", 0.9]]]
    best = [{"alternatives": alts, "best": _amounts(parse_best([Alternative(t, c) for t, c in alts], aliases))}
            for alts in alternatives]

    # Her turn: what was heard, made into her payment by the group's rules, and read back.
    from ..routes.understand import amounts_answer
    balances = {"no_loan": Balance(1200, 0), "loan_rule": Balance(1200, 5000),
                "loan_schedule": Balance(1200, 5000, (("interest", 50), ("principal", 500)))}
    rules = {"monthly_100": GroupRules(100, 1, 1), "weekly_50": GroupRules(50, 2, 4)}
    names = {"Sunita": ("सुनीता", "Sunita"), "Rose": (roman_to_devanagari("Rose"), "Rose")}
    heard = ["सौ बचत, पाँच सौ किस्त", "पाँच सौ", "सौ बचत, पचास एक्स्ट्रा बचत", "सौ बचत, बीस रुपये पासबुक फीस",
             "बीस रुपये पासबुक फीस", "सौ बचत, छह हज़ार किस्त", "155 बचत", "सौ बचत, पचास जुर्माना", "",
             "सुनीता और मीना सौ बचत", "पचास बचत, पचास एक्स्ट्रा बचत", "सौ किस्त", "चालीस", "सौ बचत, दो सौ बचत",
             "साढ़े तीन", "सौ बचत, साढ़े तीन किस्त", "दस हज़ार", "पाँच हज़ार पचास किस्त"]
    from ..ledger.engine import interest_now
    turns = []
    for text in heard:
        for b_name, balance in balances.items():
            for r_name, rule in rules.items():
                for who, name in names.items():
                    if who == "Rose" and (b_name, r_name) != ("loan_rule", "monthly_100"):
                        continue
                    for confidence in ((0.0, 0.5) if text == "सौ बचत, पाँच सौ किस्त" else (0.0,)):
                        r = parse_best([Alternative(text, confidence)] if text else [], aliases)
                        out = amounts_answer(r, name, balance, rule)
                        turns.append({"text": text, "confidence": confidence, "name": list(name),
                                      "balance": {"loan_principal": balance.loan_principal,
                                                  "interest_now": interest_now(balance, rule)},
                                      "rules": asdict(rule), "out": out.model_dump()})
    return {"_note": f"Written by python -m app.voice.phone_fixtures from the server's parser ({lang}).",
            "members": [asdict(p) | {"aliases": list(p.aliases)} for p in people],
            "cases": cases, "best": best, "turns": turns}


def _readback_cases(lang: str) -> dict:
    numbers = sorted({*range(0, 131), 150, 199, 200, 250, 999, 1000, 1001, 1100, 1500, 4550, 9999, 10000, 12345,
                      99999, 100000, 100001, 125000, 150000, 999999, 1000000, 1234567, 9999999})
    names = [("सुनीता", "Sunita"), (roman_to_devanagari("Rose Mary"), "Rose Mary")]
    amounts = [(100, None, None), (None, 500, None), (None, None, 20), (100, 500, None), (100, 500, 20),
               (0, 500, None), (100, 0, 0), (1500, 12345, 50)]
    return {
        "_note": f"Written by python -m app.voice.phone_fixtures from the server's read-back ({lang}).",
        "words": [[n, to_words(n, lang), to_words(n, lang, roman=True)] for n in numbers],
        "rupees": [[n, format_rupees(n)] for n in (*numbers[:20], -1, -1500, -150000, 123456789, 10000000)],
        "dates": [[d, asdict(date_line(d))] for d in ("2026-01-01", "2026-02-28", "2026-12-08", "2027-07-31")],
        "heard": [[[s, r, f, t], asdict(heard_amounts(s, r, f, t))]
                  for s, r, f in amounts for t in (None,)] + [[[None, None, None, 600], asdict(heard_amounts(total=600))]],
        "read_back": [[list(name), [s, r, f], v, asdict(read_back(name, s, r, f, voluntary=v))]
                      for name in names for s, r, f in amounts for v in (None, 0, 50)],
        "dues": [[list(name), d, asdict(dues_line(name, Dues(member_id="M", **d)))]
                 for name in names for d in (
                     {"savings": 100, "voluntary": 0, "interest": 50, "instalment": 550, "fines": 0, "arrears": 0},
                     {"savings": 100, "voluntary": 50, "interest": 0, "instalment": 0, "fines": 10, "arrears": 200},
                     {"savings": 0, "voluntary": 0, "interest": 0, "instalment": 0, "fines": 0, "arrears": 0},
                     {"savings": 50, "voluntary": 0, "interest": 13, "instalment": 13, "fines": 0, "arrears": 0})],
        "request": [[list(name), kind, amount, asdict(read_back_request(name, kind, amount))]
                    for name in names for kind in ("loan", "withdrawal") for amount in (500, 10000, 125000)],
        "group_money": [[kind, amount, extra, asdict(group_money_line(kind, amount, **extra))] for kind, amount, extra in (
            ("grant", 5000, {"purpose": "SRLM revolving fund"}), ("other_receipt", 150, {"purpose": "naya sadasya shulk"}),
            ("expense", 120, {"purpose": "register aur pen"}), ("bank_deposit", 12000, {}), ("bank_withdrawal", 2500, {}),
            ("vo_repayment", 3000, {"institution": "VO", "interest": 250}), ("vo_repayment", 1000, {"institution": "Bank", "interest": 0}))],
        "roman_to_devanagari": [[w, roman_to_devanagari(w)] for w in (
            "Sunita", "Rekha", "Meena", "Kiran", "Pushpa", "Anita", "Savitri", "Gita", "Lalita", "Kamla", "sangeeta",
            "lakshmi", "chhaya", "priya", "jyoti", "x", "qasim", "Rose Mary", "Aarti", "Bhanu", "Zeenat", "Ankita", "")],
        "devanagari_to_roman": [[w, devanagari_to_roman(w)] for w in (
            "सुनीता", "रेखा", "मीना", "किरण", "पुष्पा", "अनीता", "सावित्री", "गीता", "ललिता", "कमला", "संगीता",
            "लक्ष्मी", "हाँ", "क्ष", "ऋतु", "a1")],
    }


def render(lang: str) -> dict[Path, str]:
    """Each file's path and its text."""
    dump = lambda data: json.dumps(data, ensure_ascii=False, indent=1) + "\n"   # noqa: E731
    all_phrases = json.loads(phrases_file(lang).read_text(encoding="utf-8"))
    phone_phrases = {k: v for k, v in all_phrases.items()
                     if k.startswith(PHONE_PHRASE_PREFIXES) or k in PHONE_PHRASES}
    return {
        FRONTEND_LANG / lang / "lexicon.json": (LANG_DIR / lang / "lexicon.json").read_text(encoding="utf-8"),
        FRONTEND_LANG / lang / "phrases.json": dump(phone_phrases),
        FIXTURES / "voice" / lang / "readback.json": dump(_readback_cases(lang)),
        FIXTURES / "voice" / lang / "parse.json": dump(_parse_cases(lang)),
    }


# Short answers in any language, Hindi among them: she may answer in either.
ANSWERS = ("हो", "होय ताई", "हो बरोबर आहे", "बरोबर आहे", "चालेल", "नाही", "नको", "बरोबर नाही", "चूक आहे", "माहीत नाही",
           "हाँ", "हाँ जी", "nahi", "ho", "nako", "पाचशे", "हो नाही", "पता नहीं", "नहीं हो पाया", "ठीक है", "सही नहीं")


def render_spoken(lang: str) -> dict[Path, str]:
    """A language the phone speaks but does not parse yet: its number words and months (lexicon),
    its phone phrases once they exist, and the server's number words to check the phone's against."""
    from ..core.language import speaking, spoken_languages

    dump = lambda data: json.dumps(data, ensure_ascii=False, indent=1) + "\n"   # noqa: E731
    numbers = sorted({*range(0, 131), 150, 199, 200, 250, 999, 1000, 1001, 1100, 1500, 4550, 9999, 10000, 12345,
                      99999, 100000, 100001, 125000, 150000, 999999, 1000000, 1234567, 9999999})
    files = {FRONTEND_LANG / lang / "lexicon.json": (LANG_DIR / lang / "lexicon.json").read_text(encoding="utf-8")}
    fixture = {"_note": f"Written by python -m app.voice.phone_fixtures from the server's read-back ({lang}).",
               "words": [[n, _to_words(n, "dev", lang), _to_words(n, "roman", lang)] for n in numbers]}
    if lang in spoken_languages():
        with speaking(lang):
            days = ("2026-01-01", "2026-02-28", "2026-12-08", "2027-07-31")
            fixture["dates"] = [[d, asdict(date_line(d))] for d in days]
            fixture["yes_no"] = [[text, yes_no(text, lang)] for text in ANSWERS]
        all_phrases = json.loads(phrases_file(lang).read_text(encoding="utf-8"))
        files[FRONTEND_LANG / lang / "phrases.json"] = dump(
            {k: v for k, v in all_phrases.items() if k.startswith(PHONE_PHRASE_PREFIXES) or k in PHONE_PHRASES})
    files[FIXTURES / "voice" / lang / "readback.json"] = dump(fixture)
    return files


def main() -> None:
    others = sorted(p.name for p in LANG_DIR.iterdir() if p.name not in PARSER_LANGUAGES
                    and (p / "pack.json").is_file() and (p / "lexicon.json").is_file())
    files = [item for lang in PARSER_LANGUAGES for item in render(lang).items()]
    files += [item for lang in others for item in render_spoken(lang).items()]
    for path, text in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(BACKEND.parent)}", file=sys.stderr)


if __name__ == "__main__":
    main()
