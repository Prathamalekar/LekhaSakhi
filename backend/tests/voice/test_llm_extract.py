"""llm_extract: the model only labels numbers our parser heard, and never sees a balance."""

import pytest

from app.voice.llm_extract import PAYMENT, REQUEST, llm_extract
from app.voice.parse.classify import IntentContext
from app.voice.parse.names import Person
from tests.voice.fakes import FakeExtractor

PEOPLE = [Person("1", "Sunita", "सुनीता"), Person("2", "Rekha", "रेखा")]
MESSY = "सुनीता जी ने पिछली बार वाला सौ और ऊपर से पाँच सौ लोन वाला दिया"
EMPTY = {"member_name": None, "savings": None, "repayment": None, "fine": None, "voluntary": None, "other": None}


def test_a_messy_sentence_becomes_a_draft_to_read_back():
    fake = FakeExtractor(EMPTY | {"member_name": "सुनीता", "savings": 100, "repayment": 500})
    draft = llm_extract(MESSY, PAYMENT, IntentContext("turn"), extractor=fake, directory=PEOPLE)
    assert draft.amounts == {"savings": 100, "repayment": 500} and draft.needs_read_back
    assert draft.member.member.id == "1"


def test_the_model_gets_the_sentence_and_the_schema_and_nothing_else():
    fake = FakeExtractor(EMPTY | {"savings": 100})
    llm_extract(MESSY, PAYMENT, IntentContext("turn"), extractor=fake, directory=PEOPLE)
    sent = fake.sent[0]
    assert sent["contents"] == MESSY
    assert "Rekha" not in str(sent) and "रेखा" not in str(sent)       # no member list
    assert "balance" not in str(sent).lower() and "baki" not in str(sent).lower()


@pytest.mark.parametrize("answer", [
    EMPTY | {"savings": 200},                    # 200 was never said
    EMPTY | {"savings": 100, "repayment": 100},  # "सौ" was said once, used twice
    EMPTY | {"savings": 100.0},                  # not a whole number
    EMPTY | {"savings": True},
    EMPTY | {"savings": -100},
    EMPTY,                                       # no amount at all
    "not json", "[1, 2]",
])
def test_a_draft_that_breaks_a_rule_is_thrown_away(answer):
    assert llm_extract(MESSY, PAYMENT, extractor=FakeExtractor(answer), directory=PEOPLE) is None


def test_no_model_no_numbers_or_a_failing_model_gives_no_draft():
    assert llm_extract(MESSY, PAYMENT, extractor=None) is None
    fake = FakeExtractor(EMPTY | {"savings": 100})
    assert llm_extract("उसने दे दिया था", PAYMENT, extractor=fake) is None and fake.sent == []
    assert llm_extract(MESSY, PAYMENT, extractor=FakeExtractor(error="timeout")) is None
    with pytest.raises(ValueError):
        llm_extract(MESSY, "balances", extractor=fake)


def test_a_loan_request_draft():
    said = "रेखा को बच्चों की फीस के लिए दस हज़ार चाहिए, बारह महीने में लौटाएगी"
    fake = FakeExtractor({"member_name": "रेखा", "kind": "loan", "amount": 10000, "months": 12,
                          "purpose": "बच्चों की फीस"})
    draft = llm_extract(said, REQUEST, extractor=fake, directory=PEOPLE)
    assert (draft.kind, draft.amount, draft.months, draft.purpose, draft.member.member.id) == (
        "loan", 10000, 12, "बच्चों की फीस", "2")
    invented = FakeExtractor({"member_name": None, "kind": "loan", "amount": 20000, "months": None, "purpose": None})
    assert llm_extract(said, REQUEST, extractor=invented) is None
