"""begin_recovery, approve_recovery and finish_recovery: two office bearers and the CRP."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.main import create_app
from tests.authenticator import Authenticator
from tests.helpers import bearers_of
from tests.identity.phones import Phone, add_crp, sign_as


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def test_a_lost_phone_is_replaced_and_every_old_key_revoked(client):
    bearers = bearers_of(client)
    kamla = bearers.person["secretary"]
    old = Phone()
    old.bind(client, kamla)
    tokens = old.sign_in(client).json()
    crp, crp_phone = add_crp(client)

    r = client.post("/api/recoveries", json={"person_id": kamla, "reason": "Phone chori ho gaya"})
    assert r.status_code == 200, r.text
    case = r.json()
    again = client.post("/api/recoveries", json={"person_id": kamla, "reason": "Phir se"})
    assert again.json()["error"]["code"] == "recovery_open"
    early = client.post(f"/api/recoveries/{case['id']}/finish", json={"public_key": Phone().public_key,
                                                                       "app_version": "1.0.0"})
    assert early.json()["error"]["code"] == "recovery_not_approved"

    # Kamla cannot sign her own case, even with her old passkey.
    assert bearers.sign(case["proposal_id"], "secretary", expect=403)["error"]["code"] == "own_request"
    bearers.sign(case["proposal_id"], "president")
    bearers.sign(case["proposal_id"], "treasurer")
    assert client.get(f"/api/recoveries/{case['id']}").json()["approved_at"] is None
    sign_as(client, case["proposal_id"], crp, crp_phone)
    assert client.get(f"/api/recoveries/{case['id']}").json()["approved_at"] is not None

    # Old phone, old sign-in and old passkey are all gone.
    assert client.get("/api/group", headers={"Authorization": f"Bearer {tokens['access_token']}"}).status_code == 401
    obs = {ob["role"]: ob for ob in client.get("/api/office-bearers").json()["office_bearers"]}
    assert obs["secretary"]["has_passkey"] is False

    new = Phone()
    done = client.post(f"/api/recoveries/{case['id']}/finish",
                       json={"public_key": new.public_key, "app_version": "1.0.1", "label": "Naya phone"})
    assert done.status_code == 200, done.text
    new.device_id = done.json()["id"]
    assert new.sign_in(client).status_code == 200
    twice = client.post(f"/api/recoveries/{case['id']}/finish", json={"public_key": Phone().public_key,
                                                                       "app_version": "1.0.1"})
    assert twice.json()["error"]["code"] == "recovery_finished"

    # She adds a fresh passkey on the new phone and can sign again.
    fresh = Authenticator()
    options = client.post(f"/api/people/{kamla}/passkeys/options").json()
    assert client.post(f"/api/people/{kamla}/passkeys", json={"credential": fresh.create(options)}).status_code == 200


def test_recovery_needs_a_reason_and_a_person_of_the_group(client):
    bearers = bearers_of(client)
    no_reason = client.post("/api/recoveries", json={"person_id": bearers.person["president"], "reason": "  "})
    assert no_reason.json()["error"]["code"] == "reason_required"
    stranger = client.post("/api/recoveries", json={"person_id": "01JZZZZZZZZZZZZZZZZZZZZZZZ", "reason": "Kho gaya"})
    assert stranger.json()["error"]["code"] == "unknown_person"


def test_roles_other_than_office_bearers_are_granted_and_ended_here(client):
    bearers_of(client)
    crp, _ = add_crp(client)
    roles = client.get("/api/roles").json()
    crp_role = next(r for r in roles if r["person_id"] == crp)
    assert crp_role["role"] == "crp"
    ob = next(r for r in roles if r["role"] == "president")
    refused = client.post(f"/api/roles/{ob['id']}/end")
    assert refused.json()["error"]["code"] == "use_office_bearers"
    assert client.post(f"/api/roles/{crp_role['id']}/end").json()["ended_at"] is not None
    assert client.post(f"/api/people/{crp}/roles", json={"role": "president"}).json()["error"]["code"] == \
        "use_office_bearers"
