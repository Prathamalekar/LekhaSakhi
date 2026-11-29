"""Reading spoken numbers (numbers.py) and speaking them back (speak_numbers.py)."""

import pytest

from app.language.normalize import tokenize
from app.language.numbers import _vocabulary, find_numbers, parse_number
from app.language.speak_numbers import format_rupees, to_hindi_words, to_roman_words


@pytest.mark.parametrize("text, expected", [
    # Digits, as Chrome's hi-IN recogniser usually returns them
    ("100", 100), ("₹150", 150), ("1,500", 1500), ("₹2,000", 2000), ("1,50,000", 150000),
    ("150.00", 150), ("१५०", 150), ("2 हज़ार", 2000),
    # Hindi, Devanagari
    ("सौ", 100), ("पाँच सौ", 500), ("पांच सौ", 500), ("छह सौ", 600), ("छः सौ", 600),
    ("चार हज़ार पाँच सौ पचास", 4550), ("चार हजार पांच सौ पचास", 4550),
    ("दो हज़ार", 2000), ("हज़ार", 1000), ("पंद्रह सौ", 1500), ("एक लाख", 100000),
    ("सत्रह", 17), ("सत्तर", 70), ("निन्यानवे", 99), ("अड़तीस", 38),
    # Fractions (the guide's list)
    ("डेढ़ सौ", 150), ("ढाई सौ", 250), ("साढ़े तीन सौ", 350), ("सवा सौ", 125),
    ("पौने दो सौ", 175), ("डेढ़ हज़ार", 1500), ("सवा दो हज़ार", 2250), ("दो हज़ार डेढ़ सौ", 2150),
    # Hindi, Roman, with spelling variety
    ("sau", 100), ("paanch sau", 500), ("panch sau", 500), ("chaar sau", 400), ("char sau", 400),
    ("aath sau pachaas", 850), ("dedh sau", 150), ("dhai sau", 250), ("saadhe teen sau", 350),
    ("do hazaar", 2000), ("do hajar", 2000),
    # English
    ("five hundred", 500), ("one hundred and fifty", 150), ("twenty five", 25),
    ("fifteen hundred", 1500), ("two thousand five hundred", 2500),
])
def test_reads_one_number(text, expected):
    assert parse_number(text) == expected


@pytest.mark.parametrize("text", [
    "", "सुनीता जी", "हाँ",
    "साढ़े तीन",      # 3.5 rupees: not whole rupees, never guessed
    "पाँच सात",       # two numbers, not one
])
def test_no_single_number(text):
    assert parse_number(text) is None


def test_two_numbers_are_kept_apart():
    spans, _ = find_numbers(tokenize("सौ बचत पाँच सौ किस्त"))
    assert [s.value for s in spans] == [100, 500]


def test_lexicon_has_no_collisions():
    # _vocabulary() raises if one normalised word maps to two values.
    assert len(_vocabulary()) > 250


def test_guide_example_is_spoken_exactly():
    assert to_hindi_words(4550) == "चार हज़ार पाँच सौ पचास"
    assert to_hindi_words(100) == "सौ"
    assert to_hindi_words(600) == "छह सौ"
    assert to_roman_words(4550) == "chaar hazaar paanch sau pachaas"


@pytest.mark.parametrize("speak", [to_hindi_words, to_roman_words])
def test_every_amount_round_trips(speak):
    # Whatever we say aloud, we must be able to read back: 0 to 50,000.
    for n in list(range(0, 1000)) + list(range(1000, 50_001, 37)):
        assert parse_number(speak(n)) == n, (n, speak(n))


def test_speaking_refuses_non_integers():
    with pytest.raises(TypeError):
        to_hindi_words(100.5)
    with pytest.raises(TypeError):
        to_hindi_words(True)


def test_indian_digit_grouping():
    assert format_rupees(950) == "₹950"
    assert format_rupees(4550) == "₹4,550"
    assert format_rupees(150000) == "₹1,50,000"
    assert format_rupees(12345678) == "₹1,23,45,678"
