"""The voice routes and /api/understand's new answers, with fake services in place of the real ones."""

import base64

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from app.routes.speech import get_dictators, get_listeners, get_speaker
from app.routes.understand import get_extractor
from app.voice.speak import clear_cache
from tests.helpers import member_ids, start_meeting
from tests.voice.fakes import EMPTY_PAYMENT, FakeDictator, FakeExtractor, FakeListener, FakeSpeaker, wav


@pytest.fixture
def app(fresh_db):
    return create_app(Settings(database_url=fresh_db, dev_sign_in=True, seed_on_start=True))


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def _understand(client, meeting_id, expect, text, member_id=None, **extra):
    r = client.post("/api/understand", json={"meeting_id": meeting_id, "member_id": member_id, "expect": expect,
                                             "alternatives": [{"text": text, "confidence": 0.9}], **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_languages_are_listed(client):
    from app.core.language import spoken_languages

    langs = client.get("/api/voice/languages").json()
    assert langs[0] == {"code": "hi", "name": "हिन्दी", "name_roman": "Hindi", "script": "Devanagari",
                        "speech_code": "hi-IN", "voices": ["sakhi"], "default_voice": "sakhi"}
    assert [lang["code"] for lang in langs] == sorted(spoken_languages())     # each pack with its phrases


def test_listen_then_understand(app, client):
    app.dependency_overrides[get_listeners] = lambda: [FakeListener("server", [("सौ बचत, पाँच सौ किस्त", 0.92)])]
    heard = client.post("/api/stt", data={"language": "hi", "expect": "amounts"},
                        files={"audio": ("turn.wav", wav(), "audio/wav")})
    assert heard.status_code == 200, heard.text
    assert heard.json() == {"alternatives": [{"text": "सौ बचत, पाँच सौ किस्त", "confidence": 0.92}],
                            "provider": "server", "language": "hi"}
    bad = client.post("/api/stt", data={"language": "ta"}, files={"audio": ("a.wav", wav(), "audio/wav")})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "language_unknown"


def test_speak_a_fixed_phrase_from_cache_and_a_line_without(app, client):
    clear_cache()
    speaker = FakeSpeaker()
    app.dependency_overrides[get_speaker] = lambda: speaker
    first = client.post("/api/tts", json={"phrase_key": "rb_question"}).json()
    again = client.post("/api/tts", json={"phrase_key": "rb_question"}).json()
    assert (first["cached"], again["cached"], again["voice"]) == (False, True, "sakhi")
    assert base64.b64decode(again["audio_base64"]) == b"RIFF" + "सही है?".encode()
    line = client.post("/api/tts", json={"text": "सुनीता जी, बचत सौ रुपये।", "pace": 0.8}).json()
    assert line["cached"] is False and speaker.calls[-1][-1] == 0.8 and len(speaker.calls) == 2
    templated = client.post("/api/tts", json={"phrase_key": "rb_savings"})       # has {amount}: not a fixed prompt
    assert templated.status_code == 422


def test_speak_without_a_key_says_key_not_set(client):
    r = client.post("/api/tts", json={"text": "नमस्ते"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "key_not_set" and r.json()["error"]["speak"]


def test_dictated_words_go_to_the_transcript_and_never_into_the_books(app, client):
    meeting = start_meeting(client)
    before = client.get(f"/api/meetings/{meeting['id']}/totals").json()
    app.dependency_overrides[get_dictators] = lambda: [FakeDictator("wispr", "सुनीता पाँच सौ बचत जमा करेगी, अगली बार")]
    r = client.post(f"/api/meetings/{meeting['id']}/dictate", data={"language": "hi"},
                    files={"audio": ("note.wav", wav(), "audio/wav")})
    assert r.status_code == 200, r.text
    u = r.json()["utterance"]
    assert (u["kind"], u["source"], r.json()["provider"]) == ("discussion", "wispr", "wispr")
    assert client.get(f"/api/meetings/{meeting['id']}/totals").json() == before
    said = [x["text"] for x in client.get(f"/api/meetings/{meeting['id']}/utterances").json()]
    assert "सुनीता पाँच सौ बचत जमा करेगी, अगली बार" in said


def test_dictate_without_a_service_says_key_not_set(client):
    meeting = start_meeting(client)
    r = client.post(f"/api/meetings/{meeting['id']}/dictate", files={"audio": ("n.wav", wav(), "audio/wav")})
    assert r.status_code == 503 and r.json()["error"]["code"] == "key_not_set"


def test_voluntary_savings_join_her_savings_and_a_fee_is_left_for_group_money(client):
    meeting, ids = start_meeting(client), member_ids(client)
    out = _understand(client, meeting["id"], "amounts", "सौ बचत, पचास एक्स्ट्रा बचत, बीस रुपये पासबुक फीस",
                      ids["Meena"])
    assert (out["savings"], out["voluntary"], out["other"]) == (150, 50, 20), out
    assert {"voluntary_in_savings", "other_receipt_separate"} <= set(out["warnings"])
    assert "स्वैच्छिक" in out["line"]["speak"] and "दूसरी रकम" in out["line"]["speak"]
    only_fee = _understand(client, meeting["id"], "amounts", "बीस रुपये पासबुक फीस", ids["Meena"])
    assert only_fee["result"] == "other_receipt" and only_fee["other"] == 20 and only_fee["total"] is None


def test_a_messy_sentence_is_drafted_by_the_model_and_read_back(app, client):
    meeting, ids = start_meeting(client), member_ids(client)
    messy = "मीना ने पिछली बार वाला सौ और ऊपर से पचास दिया"
    assert _understand(client, meeting["id"], "amounts", messy, ids["Meena"])["result"] == "unclear"   # no model
    fake = FakeExtractor(EMPTY_PAYMENT | {"member_name": "मीना", "savings": 100, "fine": 50})
    app.dependency_overrides[get_extractor] = lambda: fake
    out = _understand(client, meeting["id"], "amounts", messy, ids["Meena"])
    assert out["result"] in ("clear", "unusual") and "llm_draft" in out["warnings"], out
    assert (out["savings"], out["fine"]) == (100, 50) and out["line"]["speak"].endswith("सही है?")
    assert fake.sent[0]["contents"] == messy
    # a draft naming someone else is not hers: ask again
    app.dependency_overrides[get_extractor] = lambda: FakeExtractor(EMPTY_PAYMENT | {"member_name": "रेखा", "savings": 100})
    assert _understand(client, meeting["id"], "amounts", messy, ids["Meena"])["result"] == "unclear"


def test_understand_intent_and_member(client):
    meeting, ids = start_meeting(client), member_ids(client)
    assert _understand(client, meeting["id"], "intent", "मुझे लोन चाहिए")["answer"] == "loan"
    assert _understand(client, meeting["id"], "intent", "किस्त गलत है", waiting_for="confirm")["answer"] == "correction"
    got = _understand(client, meeting["id"], "member", "पुष्पा जी")
    assert got["answer"] == ids["Pushpa"] and got["confidence"] == 1.0 and got["line"]["speak"].startswith("पुष्पा")
    torn = _understand(client, meeting["id"], "member", "रेखा और मीना")
    assert torn["result"] == "unclear" and set(torn["candidates"]) == {ids["Rekha"], ids["Meena"]}
    nobody = _understand(client, meeting["id"], "member", "रानी")
    assert nobody["answer"] is None and nobody["line"]["speak"] == "किसका नाम लिया? नाम दोबारा बोलिए।"
