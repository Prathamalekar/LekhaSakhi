"""record_consent, withdraw_consent, set_pin and check_pin, through the API."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import WITH_CONSENT, member_ids


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def notice(client) -> dict:
    return client.get("/api/consent-notice").json()


def consent(client, member_id: str, purposes: list[str], said: str = "हाँ जी", version: str | None = None):
    return client.post(f"/api/members/{member_id}/consents",
                       json={"purposes": purposes, "said": said, "notice_version": version or notice(client)["version"]})


def test_the_notice_is_spoken_in_devanagari_with_a_line_per_purpose(client):
    body = notice(client)
    assert len(body["lines"]) == 1 + len(body["purposes"]) and "aadhaar_check" in body["purposes"]
    assert all(any("ऀ" <= ch <= "ॿ" for ch in line["speak"]) for line in body["lines"])


def test_her_haan_is_kept_with_the_notice_version(client):
    meena = member_ids(client)["Meena"]
    r = consent(client, meena, ["keep_records", "voice_match"], said="haan ji")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["given"] == ["keep_records", "voice_match"]
    assert {a["notice_version"] for a in body["answers"]} == {notice(client)["version"]}
    assert body["answers"][-1]["said"] == "haan ji"


def test_an_unclear_answer_an_old_notice_and_an_unknown_purpose_are_refused(client):
    meena = member_ids(client)["Meena"]
    for purposes, said, version, code in ((["keep_records"], "pata nahi", None, "consent_not_yes"),
                                          (["keep_records"], "nahi", None, "consent_not_yes"),
                                          (["keep_records"], "haan", "2020-01-01.1", "consent_notice_old"),
                                          (["sell_data"], "haan", None, "consent_purpose_unknown")):
        r = consent(client, meena, purposes, said, version)
        assert r.json()["error"]["code"] == code
    assert client.get(f"/api/members/{meena}/consents").json()["given"] == ["keep_records"]   # from joining


def test_withdrawing_stops_that_use_and_is_appended(client):
    meena = member_ids(client)["Meena"]
    consent(client, meena, ["whatsapp_receipts"])
    r = client.post(f"/api/members/{meena}/consents/whatsapp_receipts/withdraw", json={"said": "band karo"})
    assert r.status_code == 200 and r.json()["given"] == ["keep_records"]
    whatsapp = [a["action"] for a in r.json()["answers"] if a["purpose"] == "whatsapp_receipts"]
    assert whatsapp == ["given", "withdrawn"]
    again = client.post(f"/api/members/{meena}/consents/whatsapp_receipts/withdraw", json={})
    assert again.json()["error"]["code"] == "consent_not_given"


def test_consent_rows_are_append_only(client, owner_engine):
    consent(client, member_ids(client)["Meena"], ["keep_records"])
    with owner_engine.begin() as conn, pytest.raises(DBAPIError):
        conn.execute(text("UPDATE consent SET said = 'nahi'"))


def test_a_member_added_by_mistake_goes_with_her_consent_but_not_once_she_has_a_pin(client, owner_engine):
    mistake = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Galti"}).json()["id"]
    assert client.delete(f"/api/members/{mistake}").json() == {"ok": True}
    with owner_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM consent WHERE member_id = :m"), {"m": mistake}).scalar() == 0
    kept = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Nayi"}).json()["id"]
    client.put(f"/api/members/{kept}/pin", json={"pin": "4826"})
    assert client.delete(f"/api/members/{kept}").json()["error"]["code"] == "has_history"


def test_pin_is_hashed_and_locks_after_five_wrong_tries(client, owner_engine):
    meena = member_ids(client)["Meena"]
    assert client.put(f"/api/members/{meena}/pin", json={"pin": "4826"}).status_code == 200
    with owner_engine.connect() as conn:
        stored = conn.execute(text("SELECT pin_hash FROM member_pin")).scalar()
    assert stored.startswith("$argon2id$") and "4826" not in stored
    ok = client.post(f"/api/members/{meena}/pin/check", json={"pin": "4826"}).json()
    assert ok["ok"] is True and ok["tries_left"] == 5
    for left in (4, 3, 2, 1):
        wrong = client.post(f"/api/members/{meena}/pin/check", json={"pin": "1357"}).json()
        assert (wrong["ok"], wrong["tries_left"]) == (False, left)
        assert str(left) in wrong["line"]["show"] and "₹" not in wrong["line"]["show"]
    last = client.post(f"/api/members/{meena}/pin/check", json={"pin": "1357"}).json()
    assert (last["ok"], last["tries_left"]) == (False, 0)
    locked = client.post(f"/api/members/{meena}/pin/check", json={"pin": "4826"})
    assert (locked.status_code, locked.json()["error"]["code"]) == (423, "pin_locked")
    client.put(f"/api/members/{meena}/pin", json={"pin": "7392"})       # a new PIN unlocks
    assert client.post(f"/api/members/{meena}/pin/check", json={"pin": "7392"}).json()["ok"] is True


@pytest.mark.parametrize("pin,code", [("12", "pin_shape"), ("12345678", "pin_shape"), ("12a4", "pin_shape"),
                                      ("0000", "pin_too_easy"), ("1234", "pin_too_easy"), ("9876", "pin_too_easy")])
def test_bad_pins_are_refused(client, pin, code):
    r = client.put(f"/api/members/{member_ids(client)['Meena']}/pin", json={"pin": pin})
    assert (r.status_code, r.json()["error"]["code"]) == (422, code)


def test_no_pin_yet(client):
    r = client.post(f"/api/members/{member_ids(client)['Meena']}/pin/check", json={"pin": "4826"})
    assert (r.status_code, r.json()["error"]["code"]) == (404, "pin_not_set")
