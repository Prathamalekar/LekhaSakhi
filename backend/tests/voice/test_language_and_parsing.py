"""language_pack, normalize, find_numbers, parse_amounts, match_member, classify_intent, to_words, read_back."""

import pytest

from app.core.errors import ApiError
from app.voice.language_pack import available_languages, language_pack
from app.voice.parse.amounts import parse_amounts
from app.voice.parse.classify import INTENTS, IntentContext, classify_intent
from app.voice.parse.names import NameIndex, Person, match_member
from app.voice.parse.normalize import normalize
from app.voice.parse.numbers import find_numbers
from app.voice.readback import read_back, read_back_request, to_words

PEOPLE = [Person("1", "Sunita", "सुनीता", ("sunitha",)), Person("2", "Sunaina", "सुनैना"),
          Person("3", "Rekha", "रेखा"), Person("4", "Anita", "अनीता")]


def test_hindi_pack_loads_with_phrases_lexicon_number_words_and_voices():
    pack = language_pack("hi")
    assert "hi" in available_languages()
    assert (pack.name, pack.speech_code, pack.script) == ("हिन्दी", "hi-IN", "Devanagari")
    assert pack.phrases["rb_question"]["speak"] == "सही है?"
    assert "fields" in pack.lexicon and "intents" in pack.lexicon
    assert {"units_devanagari", "multipliers", "fractions_fixed"} <= set(pack.number_words)
    assert pack.voice() == {"sarvam": {"model": "bulbul:v3", "speaker": "ishita"}}


@pytest.mark.parametrize("call", [
    lambda: language_pack("xx"), lambda: language_pack("hi").voice("robot"), lambda: normalize("सौ", "ta"),
    lambda: find_numbers(["सौ"], "ta"), lambda: parse_amounts("सौ बचत", lang="ta"), lambda: to_words(5, "ta"),
    lambda: classify_intent("हाँ", lang="ta")])
def test_an_unknown_language_or_voice_is_refused_with_a_spoken_reason(call):
    with pytest.raises(ApiError) as e:
        call()
    assert e.value.status == 422 and e.value.speak


def test_normalize_and_find_numbers_take_a_language():
    tokens = normalize("₹1,500 किश्त, ढाई सौ बचत", "hi")
    spans, warnings = find_numbers(tokens, "hi")
    assert [s.value for s in spans] == [1500, 250] and not warnings


def test_voluntary_savings_and_other_receipts_are_tagged():
    r = parse_amounts("सौ बचत, पचास एक्स्ट्रा बचत, बीस रुपये पासबुक फीस")
    assert r.kind == "clear" and r.amounts() == {"savings": 100, "voluntary": 50, "other": 20} and r.total == 170
    assert parse_amounts("पचास एक्स्ट्रा, सौ एक्स्ट्रा").warnings == ["conflicting_voluntary"]


def test_match_member_gives_a_confidence_and_asks_again_below_the_threshold():
    exact = match_member("सुनीता जी", PEOPLE)
    assert exact.member.id == "1" and exact.confidence == 1.0 and not exact.ask_again
    fuzzy = match_member("रेका", NameIndex(PEOPLE))
    assert fuzzy.member.id == "3" and 0.8 <= fuzzy.confidence < 1.0
    unknown = match_member("कमला", PEOPLE)
    assert unknown.ask_again and unknown.confidence < 0.8
    two = match_member("रेखा और अनीता", PEOPLE)
    assert two.ask_again and {p.id for p in two.candidates} == {"3", "4"}
    assert match_member("अनीता जी सौ बचत", PEOPLE).member.id == "4"


def test_classify_intent_covers_every_intent_in_the_spec():
    seen = {classify_intent(t, IntentContext(w)) for t, w in [
        ("सौ बचत", None), ("हाँ", "confirm"), ("नहीं", "confirm"), ("किस्त गलत है", "confirm"),
        ("मेरा लोन कितना बाकी है?", None), ("मुझे लोन चाहिए", None), ("बचत निकालनी है", None),
        ("बीस हज़ार जोड़ना है", None), ("मुझे शिकायत करनी है", None), ("समझ नहीं आया", None)]}
    assert seen == set(INTENTS)
    assert classify_intent("नमस्ते") is None and classify_intent("") is None
    assert classify_intent("पाँच सौ", IntentContext("turn")) == "payment"
    assert classify_intent("पाँच सौ") is None          # a bare number outside a turn decides nothing


def test_to_words_and_read_back_in_words_and_digits():
    assert to_words(4550) == "चार हज़ार पाँच सौ पचास"
    assert to_words(4550, roman=True) == "chaar hazaar paanch sau pachaas"
    line = read_back(("सुनीता", "Sunita"), 150, 500, voluntary=50)
    assert "डेढ़ सौ" not in line.speak and "एक सौ पचास रुपये" in line.speak and "पचास रुपये स्वैच्छिक" in line.speak
    assert "₹150" in line.show and line.speak.endswith("सही है?")
    req = read_back_request(("सुनीता", "Sunita"), "loan", 10000)
    assert req.speak == "सुनीता जी, लोन दस हज़ार रुपये। सही है?" and "₹10,000" in req.show
