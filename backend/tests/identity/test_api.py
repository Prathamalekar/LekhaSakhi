"""The office-bearer and passkey routes, end to end with a software authenticator."""

import pytest
from fastapi.testclient import TestClient

from app.core.settings import Settings
from app.identity import Person, current_person
from app.main import create_app
from tests.authenticator import Authenticator
from tests.helpers import member_ids


@pytest.fixture
def client(fresh_db):
    app = create_app(Settings(database_url=fresh_db, dev_sign_in=True))
    with TestClient(app) as c:
        c.post("/api/demo/reset", json={"with_demo": True})
        yield c


def appoint(client) -> dict[str, str]:
    ids = member_ids(client)
    r = client.put("/api/office-bearers", json={"president": ids["Sunita"], "secretary": ids["Kamla"],
                                               "treasurer": ids["Rekha"], "resolution": "Haath uthaakar"})
    assert r.status_code == 200, r.text
    return {ob["role"]: ob["person_id"] for ob in r.json()["office_bearers"]}


def register(client, person_id: str, phone: Authenticator) -> dict:
    options = client.post(f"/api/people/{person_id}/passkeys/options").json()
    return client.post(f"/api/people/{person_id}/passkeys", json={"credential": phone.create(options)})


def test_appoint_then_register_fingerprints(client):
    people = appoint(client)
    assert client.get("/api/office-bearers").json()["locked"] is False
    r = register(client, people["president"], Authenticator())
    assert r.status_code == 200 and "Sunita" in r.json()["show"]
    body = client.get("/api/office-bearers").json()
    assert body["locked"] is True
    assert [ob["has_passkey"] for ob in body["office_bearers"]] == [True, False, False]


def test_once_locked_the_posts_change_only_with_the_office_bearers_approval(client):
    people = appoint(client)
    register(client, people["president"], Authenticator())
    ids = member_ids(client)
    r = client.put("/api/office-bearers", json={"president": ids["Meena"], "secretary": ids["Kamla"],
                                               "treasurer": ids["Rekha"]})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "office_bearers_locked")


def test_only_an_office_bearer_gets_a_passkey_here(client):
    appoint(client)
    r = client.post("/api/people/01JZZZZZZZZZZZZZZZZZZZZZZZ/passkeys/options")
    assert (r.status_code, r.json()["error"]["code"]) == (404, "unknown_person")


def test_a_person_without_a_role_cannot_appoint(client):
    ids = member_ids(client)
    client.app.dependency_overrides[current_person] = lambda: Person(id="nobody", name="x", all_groups=True)
    r = client.put("/api/office-bearers", json={"president": ids["Sunita"], "secretary": ids["Kamla"],
                                               "treasurer": ids["Rekha"]})
    assert (r.status_code, r.json()["error"]["code"]) == (403, "not_allowed")


def test_an_office_bearer_cannot_be_removed_as_a_member(client):
    appoint(client)
    r = client.delete(f"/api/members/{member_ids(client)['Sunita']}")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "has_history")
