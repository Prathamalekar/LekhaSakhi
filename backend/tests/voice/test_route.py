"""`route_intent`: her sentence opens a screen. The model picks a place from the list, nothing else."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from app.routes.speech import get_router
from app.voice.route import PLACES, route_intent
from tests.voice.fakes import FakeExtractor

SHE_SAID = "मुझे पाँच हज़ार का लोन चाहिए"


def test_the_model_picks_one_of_the_places_she_may_use():
    model = FakeExtractor({"place": "loan_request"})
    assert route_intent(SHE_SAID, ["khata", "loan_request", "made_up"], extractor=model) == "loan_request"
    sent = model.sent[0]
    assert sent["schema"]["properties"]["place"]["enum"] == ["khata", "loan_request", "unknown"]
    assert "made_up" not in sent["contents"] and SHE_SAID in sent["contents"]


@pytest.mark.parametrize("answer", [{"place": "group"}, {"place": "unknown"}, {"amount": 5000}, "not json", ["x"]])
def test_anything_but_an_offered_place_is_no_answer(answer):
    assert route_intent(SHE_SAID, ["khata", "loan_request"], extractor=FakeExtractor(answer)) is None


def test_no_model_a_failed_model_or_nothing_said_is_no_answer():
    assert route_intent(SHE_SAID, list(PLACES), extractor=None) is None
    assert route_intent(SHE_SAID, list(PLACES), extractor=FakeExtractor(error="timeout")) is None
    assert route_intent("   ", list(PLACES), extractor=FakeExtractor({"place": "khata"})) is None
    assert route_intent(SHE_SAID, [], extractor=FakeExtractor({"place": "khata"})) is None


@pytest.fixture
def app(fresh_db):
    return create_app(Settings(database_url=fresh_db, dev_sign_in=True))


def test_the_route_answers_with_the_place_or_says_the_model_is_not_set(app):
    with TestClient(app) as client:
        unset = client.post("/api/v1/voice/route", json={"text": SHE_SAID, "places": ["loan_request"]})
        assert unset.json() == {"place": None, "source": "not_set"}
        app.dependency_overrides[get_router] = lambda: FakeExtractor({"place": "loan_request"})
        r = client.post("/api/v1/voice/route", json={"text": SHE_SAID, "places": ["khata", "loan_request"]})
        assert r.json() == {"place": "loan_request", "source": "gemini"}
        long = client.post("/api/v1/voice/route", json={"text": "x" * 301, "places": ["khata"]})
        assert long.status_code == 422
