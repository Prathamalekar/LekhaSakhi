"""add_member, update_member, set_member_status, add_name_variant and member_directory."""

import base64
import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.settings import Settings
from app.main import create_app
from tests.helpers import WITH_CONSENT, bearers_of, member_ids

KEY = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True, field_encryption_key=KEY))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def test_nothing_about_her_is_saved_before_her_haan(client, owner_engine):
    before = len(member_ids(client))
    none = client.post("/api/members", json={"name_roman": "Radha"})
    assert (none.status_code, none.json()["error"]["code"]) == (403, "consent_missing")
    said_no = client.post("/api/members", json={"name_roman": "Radha",
                                                "consent": {**WITH_CONSENT["consent"], "said": "nahi"}})
    assert said_no.json()["error"]["code"] == "consent_not_yes"
    other_purpose = client.post("/api/members", json={"name_roman": "Radha",
                                                      "consent": {**WITH_CONSENT["consent"], "purposes": ["voice_match"]}})
    assert other_purpose.json()["error"]["code"] == "consent_missing"
    assert len(member_ids(client)) == before
    ok = client.post("/api/members", json={**WITH_CONSENT, "name_roman": "Radha", "aliases": ["raadha"]})
    assert ok.status_code == 200
    consents = client.get(f"/api/members/{ok.json()['id']}/consents").json()
    assert consents["given"] == ["keep_records"] and consents["answers"][0]["said"] == "haan"
    profile = client.get(f"/api/members/{ok.json()['id']}/profile").json()
    assert profile["name_variants"] == ["radha", "raadha"] and profile["joined_on"] is not None


def test_profile_fields_kyc_is_masked_and_aadhaar_never_taken(client, owner_engine):
    meena = member_ids(client)["Meena"]
    r = client.patch(f"/api/members/{meena}/profile", json={
        "relation_name": "Ramesh", "relation_type": "husband", "age_years": 34, "phones": ["9876543210"],
        "kyc_document_type": "Voter ID", "kyc_id_type": "epic", "kyc_id_number": "ABC1234567",
        "insurance_type": "PMJJBY", "insurance_valid_until": "2027-05-31", "cadre_role": "Bank Sakhi",
        "nominee_name": "Pooja", "nominee_relation": "daughter"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kyc_id_masked"] == "XXXX4567" and body["aadhaar_verified"] is None
    assert "ABC1234567" not in str(body)
    with owner_engine.connect() as conn:
        sealed = conn.execute(text("SELECT kyc_id_sealed FROM member WHERE id = :m"), {"m": meena}).scalar()
    assert sealed.startswith("v1.") and "ABC1234567" not in sealed
    for bad in ({"kyc_id_type": "Aadhaar", "kyc_id_number": "X1234"}, {"kyc_id_number": "1234 5678 9012"}):
        refused = client.patch(f"/api/members/{meena}/profile", json=bad)
        assert refused.json()["error"]["code"] == "aadhaar_number_refused"
    assert client.patch(f"/api/members/{meena}/profile", json={"phones": ["12345"]}).json()["error"]["code"] == \
        "member_phone"
    assert client.patch(f"/api/members/{meena}/profile", json={"gender": "x"}).json()["error"]["code"] == \
        "profile_value"


def test_leaving_marks_her_settlement_due(client):
    bearers_of(client)
    ids = member_ids(client)
    left = client.post(f"/api/members/{ids['Meena']}/status", json={"status": "left", "reason": "Shaadi ke baad gaon chhoda"})
    assert left.status_code == 200, left.text
    assert left.json()["status"] == "left" and left.json()["settlement_pending"] is True and left.json()["left_on"]
    assert client.post(f"/api/members/{ids['Meena']}/status", json={"status": "inactive"}).json()["error"][
        "code"] == "reason_required"
    sunita = client.post(f"/api/members/{ids['Sunita']}/status", json={"status": "left", "reason": "x"})
    assert sunita.json()["error"]["code"] == "member_is_office_bearer"
    gone = client.post(f"/api/members/{ids['Meena']}/status", json={"status": "deceased", "reason": "Dehaant"})
    assert gone.json()["status"] == "deceased"
    assert client.post(f"/api/members/{ids['Meena']}/status", json={"status": "active"}).json()["error"][
        "code"] == "member_deceased"
    statuses = {m["name_roman"]: m["status"] for m in client.get("/api/group").json()["members"]}
    assert statuses["Meena"] == "deceased" and statuses["Sunita"] == "active"


def test_name_variants_feed_the_matcher_and_never_clash(client):
    ids = member_ids(client)
    taught = client.post(f"/api/members/{ids['Meena']}/name-variants", json={"text": "मीनू"})
    assert "मीनू" in taught.json()["name_variants"]
    assert client.post(f"/api/members/{ids['Meena']}/name-variants", json={"text": "मीनू"}).json()["error"][
        "code"] == "name_variant_known"
    clash = client.post(f"/api/members/{ids['Meena']}/name-variants", json={"text": "Sunita"})
    assert clash.json()["error"]["code"] == "name_variant_clash"
    asked = client.post("/api/assistant/ask", json={"question": "मीनू की बचत कितनी है"})   # the taught spelling
    assert asked.status_code == 200, asked.text
    assert asked.json()["answer"]["speak"].startswith("मीना जी")


def test_directory_changes_version_when_a_member_changes(client):
    bearers_of(client)
    first = client.get("/api/directory").json()
    sunita = next(m for m in first["members"] if m["name_roman"] == "Sunita")
    assert sunita["roles"] == ["president"] and "sunitha" in sunita["variants"]
    client.post(f"/api/members/{sunita['member_id']}/name-variants", json={"text": "sunitaa"})
    assert client.get("/api/directory").json()["version"] != first["version"]
