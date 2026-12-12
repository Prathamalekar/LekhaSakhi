"""bind_device, revoke_device, issue_session and refresh_session, through the API."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import bearers_of
from tests.identity.phones import Phone, add_crp, sign_as


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def bearer(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def test_a_bound_phone_signs_in_and_sees_only_her_group(client):
    president = bearers_of(client).person["president"]
    phone = Phone()
    assert phone.bind(client, president).status_code == 200
    r = phone.sign_in(client)
    assert r.status_code == 200, r.text
    tokens = r.json()
    assert tokens["person_id"] == president and tokens["token_type"] == "Bearer"
    group = client.get("/api/group", headers=bearer(tokens))
    assert group.status_code == 200 and group.json()["members"]


def test_webcrypto_raw_signatures_are_accepted(client):
    phone = Phone(raw_signature=True)
    phone.bind(client, bearers_of(client).person["secretary"])
    assert phone.sign_in(client).status_code == 200


def test_a_challenge_is_single_use_and_bound_to_its_phone(client):
    people = bearers_of(client).person
    mine, other = Phone(), Phone()
    mine.bind(client, people["president"])
    other.bind(client, people["secretary"])
    proof = mine.proof(client)
    stolen = client.post("/api/sessions", json={"device_id": other.device_id, **proof})
    assert (stolen.status_code, stolen.json()["error"]["code"]) == (401, "device_proof_failed")
    again = client.post("/api/sessions", json={"device_id": mine.device_id, **proof})
    assert (again.status_code, again.json()["error"]["code"]) == (401, "device_proof_reused")


def test_another_key_cannot_answer_for_the_phone(client):
    phone, thief = Phone(), Phone()
    phone.bind(client, bearers_of(client).person["president"])
    challenge = client.post("/api/sessions/challenge", json={"device_id": phone.device_id}).json()["challenge"]
    r = client.post("/api/sessions", json={"device_id": phone.device_id, "challenge": challenge,
                                           "signature": thief.sign(challenge)})
    assert (r.status_code, r.json()["error"]["code"]) == (401, "device_proof_failed")


def test_refresh_rotates_and_a_reused_refresh_token_ends_the_family(client):
    phone = Phone()
    phone.bind(client, bearers_of(client).person["president"])
    first = phone.sign_in(client).json()
    second = phone.refresh(client, first["refresh_token"])
    assert second.status_code == 200 and second.json()["refresh_token"] != first["refresh_token"]
    assert client.get("/api/group", headers=bearer(first)).status_code == 401       # replaced
    reused = phone.refresh(client, first["refresh_token"])
    assert (reused.status_code, reused.json()["error"]["code"]) == (401, "session_reused")
    assert client.get("/api/group", headers=bearer(second.json())).status_code == 401
    assert phone.refresh(client, second.json()["refresh_token"]).status_code == 401


def test_an_expired_access_token_is_refused(client, owner_engine):
    phone = Phone()
    phone.bind(client, bearers_of(client).person["president"])
    tokens = phone.sign_in(client).json()
    with owner_engine.begin() as conn:
        conn.execute(text("UPDATE device_session SET access_expires_at = access_expires_at - :d"),
                     {"d": timedelta(minutes=16)})
    r = client.get("/api/group", headers=bearer(tokens))
    assert (r.status_code, r.json()["error"]["code"]) == (401, "sign_in_expired")


def test_without_dev_sign_in_every_request_needs_a_token(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=False))
    with TestClient(app) as c:
        r = c.get("/api/group")
        assert (r.status_code, r.json()["error"]["code"]) == (401, "sign_in_needed")
        assert c.get("/api/health").status_code == 200
        bad = c.get("/api/group", headers={"Authorization": "Bearer nope"})
        assert bad.status_code == 401


def test_one_group_phone_per_group_and_no_passkeys_on_it(client):
    people = bearers_of(client).person
    shared = Phone()
    assert shared.bind(client, people["secretary"], kind="group_phone").status_code == 200
    second = Phone().bind(client, people["treasurer"], kind="group_phone")
    assert (second.status_code, second.json()["error"]["code"]) == (409, "group_phone_exists")
    tokens = shared.sign_in(client).json()
    r = client.post(f"/api/people/{people['secretary']}/passkeys/options", headers=bearer(tokens))
    assert (r.status_code, r.json()["error"]["code"]) == (403, "passkey_not_on_shared_phone")


def test_a_bad_key_and_a_known_key_are_refused(client):
    president = bearers_of(client).person["president"]
    bad = client.post("/api/devices", json={"person_id": president, "public_key": "A" * 60, "app_version": "1"})
    assert (bad.status_code, bad.json()["error"]["code"]) == (422, "device_key_bad")
    phone = Phone()
    phone.bind(client, president)
    assert phone.bind(client, president).json()["error"]["code"] == "device_known"


def test_play_integrity_when_configured(client):
    class Integrity:
        def check(self, token, public_key):
            return token == "genuine"

    client.app.state.integrity_checker = Integrity()
    president = bearers_of(client).person["president"]
    refused = Phone().bind(client, president, integrity_token="patched")
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "device_integrity_failed")
    ok = Phone().bind(client, president, integrity_token="genuine")
    assert ok.status_code == 200 and ok.json()["integrity"] == "passed"


def test_revoking_a_phone_needs_two_office_bearers_and_the_crp(client):
    bearers = bearers_of(client)
    phone = Phone()
    phone.bind(client, bearers.person["treasurer"])
    tokens = phone.sign_in(client).json()
    crp, crp_phone = add_crp(client)
    r = client.post(f"/api/devices/{phone.device_id}/revocations", json={"reason": "Phone kho gaya"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["kind"] == "revoke_device" and p["required_count"] == 3
    assert {s["role"] for s in p["signers"]} == {"president", "secretary", "treasurer", "crp"}
    treasurer = next(s for s in p["signers"] if s["role"] == "treasurer")
    assert treasurer["why_not"] == "own_request"            # it is her phone
    bearers.sign(p["id"], "president")
    bearers.sign(p["id"], "secretary")
    assert client.get(f"/api/proposals/{p['id']}").json()["status"] == "waiting"   # the CRP must sign too
    done = sign_as(client, p["id"], crp, crp_phone)
    assert done["status"] == "executed"
    assert client.get("/api/group", headers=bearer(tokens)).status_code == 401
    again = client.post("/api/sessions/challenge", json={"device_id": phone.device_id})
    assert (again.status_code, again.json()["error"]["code"]) == (401, "device_revoked")


def test_two_office_bearers_alone_or_three_without_the_crp_are_not_enough(client):
    bearers = bearers_of(client)
    phone = Phone()
    phone.bind(client, bearers.person["president"])
    add_crp(client)
    p = client.post(f"/api/devices/{phone.device_id}/revocations", json={"reason": "Kho gaya"}).json()
    bearers.sign(p["id"], "secretary")
    after = bearers.sign(p["id"], "treasurer")
    assert after["status"] == "waiting"
    assert "1" in client.get(f"/api/proposals/{p['id']}").json()["status_line"]["show"]


def test_dev_sign_in_is_off_by_default_and_only_ever_local(fresh_db, monkeypatch):
    monkeypatch.delenv("DEV_SIGN_IN", raising=False)
    assert Settings().dev_sign_in is False and Settings.from_env().dev_sign_in is False
    monkeypatch.setenv("DEV_SIGN_IN", "true")
    assert Settings.from_env().dev_sign_in is True
    with pytest.raises(RuntimeError, match="DEV_SIGN_IN"):
        create_app(Settings(database_url=fresh_db, dev_sign_in=True, webauthn_rp_id="lekhasakhi.example"))
    create_app(Settings(database_url=fresh_db, dev_sign_in=False, webauthn_rp_id="lekhasakhi.example"))
