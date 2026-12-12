"""enrol_voice, check_voice and aadhaar_check, with fake providers."""

import base64
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import member_ids

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


class FakeVoice:
    """Audio b"<speaker>:<liveness>" -> a fixed embedding per speaker."""
    name = "fake-ecapa-1"
    speakers = {b"meena": [1.0, 0.2, 0.1], b"rekha": [0.1, 1.0, 0.3]}

    def embed(self, audio: bytes):
        speaker, _, live = audio.partition(b":")
        return list(self.speakers[speaker]), float(live or 1)


class FakePartner:
    name = "fake-asa"

    def __init__(self, answer=(True, "TXN-778899")):
        self.answer, self.seen = answer, []

    def verify(self, token, method):
        self.seen.append((token, method))
        return self.answer


def clip(text_: bytes) -> str:
    return base64.b64encode(text_).decode()


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, field_encryption_key=KEY))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def agree(client, member_id: str, purpose: str):
    version = client.get("/api/consent-notice").json()["version"]
    r = client.post(f"/api/members/{member_id}/consents",
                    json={"purposes": [purpose], "said": "haan", "notice_version": version})
    assert r.status_code == 200, r.text


def test_voice_match_needs_consent_and_a_model(client):
    meena = member_ids(client)["Meena"]
    body = {"clips": [clip(b"meena:0.9")] * 3}
    assert client.post(f"/api/members/{meena}/voiceprint", json=body).json()["error"]["code"] == "consent_missing"
    agree(client, meena, "voice_match")
    r = client.post(f"/api/members/{meena}/voiceprint", json=body)
    assert (r.status_code, r.json()["error"]["code"]) == (503, "voice_match_not_set")


def test_voiceprint_is_encrypted_and_the_score_is_only_advisory(client, owner_engine):
    client.app.state.voice_model = FakeVoice()
    meena = member_ids(client)["Meena"]
    agree(client, meena, "voice_match")
    r = client.post(f"/api/members/{meena}/voiceprint", json={"clips": [clip(b"meena:0.9")] * 3})
    assert r.status_code == 200 and r.json()["samples"] == 3
    with owner_engine.connect() as conn:
        sealed = conn.execute(text("SELECT sealed_embedding FROM voiceprint")).scalar()
    assert sealed.startswith("v1.")
    same = client.post(f"/api/members/{meena}/voiceprint/check", json={"clip": clip(b"meena:0.95")}).json()
    assert same["matches"] is True and same["advisory"] is True and same["score"] > 0.99
    other = client.post(f"/api/members/{meena}/voiceprint/check", json={"clip": clip(b"rekha:0.95")}).json()
    assert other["matches"] is False and "PIN" in other["line"]["show"]
    replay = client.post(f"/api/members/{meena}/voiceprint/check", json={"clip": clip(b"meena:0.1")}).json()
    assert replay["live"] is False and replay["matches"] is False


def test_enrolment_needs_three_live_clips(client):
    client.app.state.voice_model = FakeVoice()
    meena = member_ids(client)["Meena"]
    agree(client, meena, "voice_match")
    few = client.post(f"/api/members/{meena}/voiceprint", json={"clips": [clip(b"meena:0.9")] * 2})
    assert few.json()["error"]["code"] == "voice_samples_few" and "₹" not in few.json()["error"]["show"]
    fake = client.post(f"/api/members/{meena}/voiceprint", json={"clips": [clip(b"meena:0.2")] * 3})
    assert fake.json()["error"]["code"] == "voice_not_live"


def test_withdrawing_voice_consent_deletes_the_voiceprint(client, owner_engine):
    client.app.state.voice_model = FakeVoice()
    meena = member_ids(client)["Meena"]
    agree(client, meena, "voice_match")
    client.post(f"/api/members/{meena}/voiceprint", json={"clips": [clip(b"meena:0.9")] * 3})
    client.post(f"/api/members/{meena}/consents/voice_match/withdraw", json={})
    with owner_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM voiceprint")).scalar() == 0


def test_without_the_field_key_the_voiceprint_says_key_not_set(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        c.app.state.voice_model = FakeVoice()
        meena = member_ids(c)["Meena"]
        agree(c, meena, "voice_match")
        r = c.post(f"/api/members/{meena}/voiceprint", json={"clips": [clip(b"meena:0.9")] * 3})
        assert (r.status_code, r.json()["error"]["code"]) == (503, "key_not_set")


def test_aadhaar_check_keeps_only_the_result(client, owner_engine):
    meena = member_ids(client)["Meena"]
    body = {"token": "otp-token-from-sdk", "method": "face"}
    assert client.post(f"/api/members/{meena}/aadhaar-check", json=body).json()["error"]["code"] == "consent_missing"
    agree(client, meena, "aadhaar_check")
    unset = client.post(f"/api/members/{meena}/aadhaar-check", json=body)
    assert (unset.status_code, unset.json()["error"]["code"]) == (503, "aadhaar_partner_not_set")
    partner = client.app.state.aadhaar_partner = FakePartner()
    r = client.post(f"/api/members/{meena}/aadhaar-check", json=body)
    assert r.status_code == 200 and r.json()["verified"] is True and r.json()["reference"] == "TXN-778899"
    assert partner.seen == [("otp-token-from-sdk", "face")]
    with owner_engine.connect() as conn:
        row = conn.execute(text("SELECT * FROM identity_check")).mappings().one()
    assert "otp-token-from-sdk" not in str(dict(row))


def test_an_aadhaar_number_is_never_taken(client):
    meena = member_ids(client)["Meena"]
    agree(client, meena, "aadhaar_check")
    partner = client.app.state.aadhaar_partner = FakePartner()
    r = client.post(f"/api/members/{meena}/aadhaar-check", json={"token": "1234 5678 9012", "method": "face"})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "aadhaar_number_refused")
    assert partner.seen == []
    client.app.state.aadhaar_partner = FakePartner(answer=(True, "123456789012"))
    bad = client.post(f"/api/members/{meena}/aadhaar-check", json={"token": "tok", "method": "fingerprint"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (502, "aadhaar_partner_bad")
