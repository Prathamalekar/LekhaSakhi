"""Short answers (intents.py): yes/no, which field, balance questions, single amounts."""

import pytest

from app.voice.parse.intents import balance_question, cash_count, one_amount, which_field, yes_no


@pytest.mark.parametrize("text, expected", [
    ("हाँ", "yes"), ("हां", "yes"), ("हा", "yes"), ("जी", "yes"), ("हाँ जी", "yes"),
    ("सही है", "yes"), ("ठीक है", "yes"), ("haan", "yes"), ("theek hai", "yes"),
    ("yes", "yes"), ("ok", "yes"), ("sahi", "yes"),
    ("नहीं", "no"), ("नही", "no"), ("ना", "no"), ("गलत", "no"), ("nahi", "no"),
    ("nahin", "no"), ("galat", "no"), ("no", "no"),
    ("जी नहीं", "no"), ("सही नहीं है", "no"), ("ठीक नहीं", "no"),
    ("हाँ नहीं", None),    # both: ask again
    ("पता नहीं", None), ("pata nahi", None),   # "I don't know" is not a no
    ("", None), ("पाँच सौ", None),   # neither: ask again
])
def test_yes_no(text, expected):
    assert yes_no(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("kisht", "repayment"), ("किस्त", "repayment"), ("किश्त गलत है", "repayment"), ("EMI", "repayment"),
    ("बचत", "savings"), ("bachat", "savings"),
    ("जुर्माना", "fine"),
    ("बचत और किस्त", None), ("पता नहीं", None),
])
def test_which_field(text, expected):
    assert which_field(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("मेरा कितना जमा है?", "savings"), ("मेरी बचत कितनी है", "savings"),
    ("मेरा बाकी बताओ", "loan"), ("mera loan kitna hai", "loan"),
    ("नमस्ते", None),
])
def test_balance_question(text, expected):
    assert balance_question(text) == expected


def test_one_amount_for_a_correction():
    assert one_amount("chaar sau") == 400
    assert one_amount("चार सौ रुपये") == 400
    assert one_amount("चार सौ या पाँच सौ") is None


def test_cash_count_can_exceed_one_payment():
    assert cash_count("aath sau pachaas") == 850
    assert cash_count("साठ हज़ार") == 60000
